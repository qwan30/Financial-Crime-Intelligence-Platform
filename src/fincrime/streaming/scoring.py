from __future__ import annotations

from collections.abc import Iterator, Mapping, Sequence
from datetime import UTC, datetime
from typing import Any

from pydantic import (
    BaseModel,
    ConfigDict,
    ModelWrapValidatorHandler,
    PrivateAttr,
    TypeAdapter,
    computed_field,
    model_validator,
)

from fincrime.features.point_in_time import AccountFeatures, account_features
from fincrime.graph.build import build_graph
from fincrime.graph.events import TransactionEvent

NeighborGroup = tuple[str, tuple[float, ...]]
AccountNeighborEdges = tuple[str, tuple[NeighborGroup, ...]]
NeighborEdges = tuple[AccountNeighborEdges, ...]

_NEIGHBOR_EDGES_ADAPTER: TypeAdapter[NeighborEdges] = TypeAdapter(NeighborEdges)
_SEEN_EDGES_ADAPTER: TypeAdapter[tuple[str, ...]] = TypeAdapter(tuple[str, ...])

_EMPTY_LEAF: tuple[Any, ...] = ()
_EMPTY_ROW: tuple[tuple[Any, ...], ...] = (_EMPTY_LEAF,) * 32
_EMPTY_ROOT: tuple[tuple[tuple[Any, ...], ...], ...] = (_EMPTY_ROW,) * 32
_FIELDS_SET: set[str] = {"last_event_key"}
_OBJECT_SETATTR = object.__setattr__
_SMALL_NEIGHBOR_LIMIT = 16


class _PSeq[T]:
    __slots__ = ("_chunks", "_tail")

    def __init__(
        self,
        chunks: tuple[tuple[T, ...], ...] = (),
        tail: tuple[T, ...] = (),
    ) -> None:
        self._chunks = chunks
        self._tail = tail

    def __len__(self) -> int:
        return (len(self._chunks) << 6) + len(self._tail)

    def __iter__(self) -> Iterator[T]:
        for chunk in self._chunks:
            yield from chunk
        yield from self._tail

    def append(self, item: T) -> _PSeq[T]:
        if len(self._tail) == 64:
            return _PSeq(self._chunks + (self._tail,), (item,))
        return _PSeq(self._chunks, self._tail + (item,))

    def get_at(self, idx: int) -> T:
        chunk_idx = idx >> 6
        if chunk_idx == len(self._chunks):
            return self._tail[idx & 63]
        return self._chunks[chunk_idx][idx & 63]

    def set_at(self, idx: int, item: T) -> _PSeq[T]:
        chunk_idx = idx >> 6
        offset = idx & 63
        if chunk_idx == len(self._chunks):
            tail = self._tail
            return _PSeq(self._chunks, tail[:offset] + (item,) + tail[offset + 1 :])
        chunk = self._chunks[chunk_idx]
        updated_chunk = chunk[:offset] + (item,) + chunk[offset + 1 :]
        return _PSeq(
            self._chunks[:chunk_idx] + (updated_chunk,) + self._chunks[chunk_idx + 1 :],
            self._tail,
        )

    def to_tuple(self) -> tuple[T, ...]:
        if not self._chunks:
            return self._tail
        items: list[T] = []
        for chunk in self._chunks:
            items.extend(chunk)
        items.extend(self._tail)
        return tuple(items)


def _seq_from_tuple[T](values: tuple[T, ...]) -> _PSeq[T]:
    if len(values) <= 64:
        return _PSeq((), values)
    full_end = (len(values) >> 6) << 6
    chunks = tuple(values[i : i + 64] for i in range(0, full_end, 64))
    return _PSeq(chunks, values[full_end:])


class _PMap[K, V]:
    __slots__ = ("_buckets", "_entries")

    def __init__(
        self,
        buckets: tuple[tuple[tuple[tuple[K, int], ...], ...], ...] = _EMPTY_ROOT,
        entries: _PSeq[tuple[K, V]] | None = None,
    ) -> None:
        self._buckets = buckets
        self._entries: _PSeq[tuple[K, V]] = entries if entries is not None else _PSeq()

    def contains(self, key: K) -> bool:
        h = hash(key)
        for existing_key, _ in self._buckets[h & 31][(h >> 5) & 31]:
            if existing_key == key:
                return True
        return False

    def get(self, key: K) -> V | None:
        h = hash(key)
        for existing_key, idx in self._buckets[h & 31][(h >> 5) & 31]:
            if existing_key == key:
                return self._entries.get_at(idx)[1]
        return None

    def set(self, key: K, value: V) -> _PMap[K, V]:
        h = hash(key)
        b1 = h & 31
        b2 = (h >> 5) & 31
        row = self._buckets[b1]
        leaf = row[b2]
        for existing_key, idx in leaf:
            if existing_key == key:
                return _PMap(self._buckets, self._entries.set_at(idx, (key, value)))
        new_idx = len(self._entries)
        new_leaf = leaf + ((key, new_idx),)
        new_row = row[:b2] + (new_leaf,) + row[b2 + 1 :]
        new_buckets = self._buckets[:b1] + (new_row,) + self._buckets[b1 + 1 :]
        return _PMap(new_buckets, self._entries.append((key, value)))

    def items(self) -> Iterator[tuple[K, V]]:
        return iter(self._entries)

    def keys_tuple(self) -> tuple[K, ...]:
        return tuple(k for k, _ in self._entries)


type _SmallNeighbors = tuple[tuple[str, _PSeq[float]], ...]
type _AccountNeighbors = _SmallNeighbors | _PMap[str, _PSeq[float]]


def _nbr_append(
    neighbors: _AccountNeighbors | None,
    neighbor_id: str,
    amount: float,
) -> _AccountNeighbors:
    if neighbors is None:
        return ((neighbor_id, _PSeq((), (amount,))),)
    if isinstance(neighbors, tuple):
        for idx, (existing_id, seq) in enumerate(neighbors):
            if existing_id == neighbor_id:
                return neighbors[:idx] + ((existing_id, seq.append(amount)),) + neighbors[idx + 1 :]
        if len(neighbors) < _SMALL_NEIGHBOR_LIMIT:
            return neighbors + ((neighbor_id, _PSeq((), (amount,))),)
        promoted: _PMap[str, _PSeq[float]] = _PMap()
        for existing_id, seq in neighbors:
            promoted = promoted.set(existing_id, seq)
        return promoted.set(neighbor_id, _PSeq((), (amount,)))

    existing_seq = neighbors.get(neighbor_id)
    updated_seq = _PSeq((), (amount,)) if existing_seq is None else existing_seq.append(amount)
    return neighbors.set(neighbor_id, updated_seq)


def _nbr_items(neighbors: _AccountNeighbors) -> Iterator[tuple[str, _PSeq[float]]]:
    if isinstance(neighbors, tuple):
        return iter(neighbors)
    return neighbors.items()


def _build_adj_pmap(edges: NeighborEdges) -> _PMap[str, _AccountNeighbors]:
    outer: _PMap[str, _AccountNeighbors] = _PMap()
    for account_id, groups in edges:
        if len(groups) <= _SMALL_NEIGHBOR_LIMIT:
            small: _SmallNeighbors = tuple(
                (neighbor_id, _seq_from_tuple(amounts)) for neighbor_id, amounts in groups
            )
            outer = outer.set(account_id, small)
        else:
            inner: _PMap[str, _PSeq[float]] = _PMap()
            for neighbor_id, amounts in groups:
                inner = inner.set(neighbor_id, _seq_from_tuple(amounts))
            outer = outer.set(account_id, inner)
    return outer


def _build_seen_pmap(edge_ids: tuple[str, ...]) -> _PMap[str, None]:
    seen: _PMap[str, None] = _PMap()
    for edge_id in edge_ids:
        seen = seen.set(edge_id, None)
    return seen


def compute_offline_features(
    events: Sequence[TransactionEvent],
    target_account: str,
    cutoff: datetime,
) -> AccountFeatures:
    """Compute point-in-time account features using the offline graph oracle."""
    graph = build_graph(events, cutoff=cutoff)
    return account_features(graph, target_account)


class OnlineGraphAccumulator(BaseModel):
    """Cumulative online feature accumulator matching NetworkX neighbor-grouped edge iteration."""

    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    last_event_key: tuple[str, str] | None = None

    _seen: _PMap[str, None] = PrivateAttr(default_factory=_PMap)
    _incoming: _PMap[str, _AccountNeighbors] = PrivateAttr(default_factory=_PMap)
    _outgoing: _PMap[str, _AccountNeighbors] = PrivateAttr(default_factory=_PMap)
    _incoming_cache: NeighborEdges | None = PrivateAttr(default=None)
    _outgoing_cache: NeighborEdges | None = PrivateAttr(default=None)
    _seen_cache: tuple[str, ...] | None = PrivateAttr(default=None)

    def __init__(
        self,
        *,
        incoming_neighbor_edges: NeighborEdges = (),
        outgoing_neighbor_edges: NeighborEdges = (),
        seen_edge_ids: tuple[str, ...] = (),
        last_event_key: tuple[str, str] | None = None,
        **extra: object,
    ) -> None:
        super().__init__(
            incoming_neighbor_edges=incoming_neighbor_edges,
            outgoing_neighbor_edges=outgoing_neighbor_edges,
            seen_edge_ids=seen_edge_ids,
            last_event_key=last_event_key,
            **extra,
        )

    @model_validator(mode="wrap")
    @classmethod
    def _validate_with_lazy_state(
        cls,
        data: Any,
        handler: ModelWrapValidatorHandler[OnlineGraphAccumulator],
    ) -> OnlineGraphAccumulator:
        if isinstance(data, OnlineGraphAccumulator):
            return data
        if not isinstance(data, Mapping):
            return handler(data)

        payload = dict(data)
        raw_inc = payload.pop("incoming_neighbor_edges", ())
        raw_out = payload.pop("outgoing_neighbor_edges", ())
        raw_seen = payload.pop("seen_edge_ids", ())

        inc_validated = _NEIGHBOR_EDGES_ADAPTER.validate_python(raw_inc, strict=True)
        out_validated = _NEIGHBOR_EDGES_ADAPTER.validate_python(raw_out, strict=True)
        seen_validated = _SEEN_EDGES_ADAPTER.validate_python(raw_seen, strict=True)

        instance = handler(payload)
        instance._incoming = _build_adj_pmap(inc_validated)
        instance._outgoing = _build_adj_pmap(out_validated)
        instance._seen = _build_seen_pmap(seen_validated)
        instance._incoming_cache = tuple(sorted(inc_validated, key=lambda item: item[0]))
        instance._outgoing_cache = tuple(sorted(out_validated, key=lambda item: item[0]))
        instance._seen_cache = seen_validated
        return instance

    @computed_field  # type: ignore[prop-decorator]
    @property
    def incoming_neighbor_edges(self) -> NeighborEdges:
        if self._incoming_cache is None:
            self._incoming_cache = tuple(
                sorted(
                    (
                        acct,
                        tuple((nbr, amts.to_tuple()) for nbr, amts in _nbr_items(nbrs)),
                    )
                    for acct, nbrs in self._incoming.items()
                )
            )
        return self._incoming_cache

    @computed_field  # type: ignore[prop-decorator]
    @property
    def outgoing_neighbor_edges(self) -> NeighborEdges:
        if self._outgoing_cache is None:
            self._outgoing_cache = tuple(
                sorted(
                    (
                        acct,
                        tuple((nbr, amts.to_tuple()) for nbr, amts in _nbr_items(nbrs)),
                    )
                    for acct, nbrs in self._outgoing.items()
                )
            )
        return self._outgoing_cache

    @computed_field  # type: ignore[prop-decorator]
    @property
    def seen_edge_ids(self) -> tuple[str, ...]:
        if self._seen_cache is None:
            self._seen_cache = self._seen.keys_tuple()
        return self._seen_cache

    @classmethod
    def _from_state(
        cls,
        seen: _PMap[str, None],
        incoming: _PMap[str, _AccountNeighbors],
        outgoing: _PMap[str, _AccountNeighbors],
        last_event_key: tuple[str, str] | None,
    ) -> OnlineGraphAccumulator:
        inst = cls.__new__(cls)
        _OBJECT_SETATTR(inst, "__dict__", {"last_event_key": last_event_key})
        _OBJECT_SETATTR(inst, "__pydantic_fields_set__", _FIELDS_SET)
        _OBJECT_SETATTR(inst, "__pydantic_extra__", None)
        _OBJECT_SETATTR(
            inst,
            "__pydantic_private__",
            {
                "_seen": seen,
                "_incoming": incoming,
                "_outgoing": outgoing,
                "_incoming_cache": None,
                "_outgoing_cache": None,
                "_seen_cache": None,
            },
        )
        return inst

    @classmethod
    def empty(cls) -> OnlineGraphAccumulator:
        return cls._from_state(_PMap(), _PMap(), _PMap(), None)

    @staticmethod
    def _step(
        seen: _PMap[str, None],
        incoming: _PMap[str, _AccountNeighbors],
        outgoing: _PMap[str, _AccountNeighbors],
        last_key: tuple[str, str] | None,
        event: TransactionEvent,
    ) -> tuple[
        _PMap[str, None],
        _PMap[str, _AccountNeighbors],
        _PMap[str, _AccountNeighbors],
        tuple[str, str],
    ]:
        if seen.contains(event.edge_id):
            raise ValueError(f"Duplicate edge_id detected: {event.edge_id}")

        current_key = (event.event_time.astimezone(UTC).isoformat(), event.edge_id)
        if last_key is not None and current_key <= last_key:
            raise ValueError(
                f"Non-monotonic stream order: current {current_key} <= last {last_key}"
            )

        new_seen = seen.set(event.edge_id, None)
        new_incoming = incoming.set(
            event.target_id,
            _nbr_append(incoming.get(event.target_id), event.source_id, event.amount),
        )
        new_outgoing = outgoing.set(
            event.source_id,
            _nbr_append(outgoing.get(event.source_id), event.target_id, event.amount),
        )
        return new_seen, new_incoming, new_outgoing, current_key

    def ingest(self, event: TransactionEvent) -> OnlineGraphAccumulator:
        private = self.__pydantic_private__
        assert private is not None
        new_seen, new_incoming, new_outgoing, current_key = OnlineGraphAccumulator._step(
            private["_seen"],
            private["_incoming"],
            private["_outgoing"],
            self.last_event_key,
            event,
        )
        return self._from_state(new_seen, new_incoming, new_outgoing, current_key)

    def ingest_many(self, events: Sequence[TransactionEvent]) -> OnlineGraphAccumulator:
        if not events:
            return self
        private = self.__pydantic_private__
        assert private is not None
        seen: _PMap[str, None] = private["_seen"]
        incoming: _PMap[str, _AccountNeighbors] = private["_incoming"]
        outgoing: _PMap[str, _AccountNeighbors] = private["_outgoing"]
        last_key: tuple[str, str] | None = self.last_event_key
        step = OnlineGraphAccumulator._step
        for event in events:
            seen, incoming, outgoing, last_key = step(seen, incoming, outgoing, last_key, event)
        return self._from_state(seen, incoming, outgoing, last_key)

    def extract_features(self, target_account: str) -> AccountFeatures:
        inc_neighbors = self._incoming.get(target_account)
        out_neighbors = self._outgoing.get(target_account)

        incoming_amounts = (
            [amt for _, amts in _nbr_items(inc_neighbors) for amt in amts]
            if inc_neighbors is not None
            else []
        )
        outgoing_amounts = (
            [amt for _, amts in _nbr_items(out_neighbors) for amt in amts]
            if out_neighbors is not None
            else []
        )

        incoming_total = sum(incoming_amounts)
        outgoing_total = sum(outgoing_amounts)
        in_degree = len(incoming_amounts)
        out_degree = len(outgoing_amounts)

        if incoming_total <= 0.0:
            pass_through_ratio = 0.0
        else:
            pass_through_ratio = min(outgoing_total / incoming_total, 1.0)

        return AccountFeatures(
            account_id=target_account,
            incoming_amount=incoming_total,
            outgoing_amount=outgoing_total,
            in_degree=in_degree,
            out_degree=out_degree,
            pass_through_ratio=pass_through_ratio,
        )

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, OnlineGraphAccumulator):
            return NotImplemented
        return (
            self.last_event_key == other.last_event_key
            and self.seen_edge_ids == other.seen_edge_ids
            and self.incoming_neighbor_edges == other.incoming_neighbor_edges
            and self.outgoing_neighbor_edges == other.outgoing_neighbor_edges
        )
