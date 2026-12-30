# FCIP Analyst Workbench Design System

## Product context

The workbench is an Operate-mode investigation console for financial-crime analysts. The interface keeps evidence, possible attribution bounds, missing data, and approval ownership visible. Synthetic data and unavailable AI are explicit states. Copy must describe possible attribution and review requirements without claiming fraud certainty.

## Visual direction

Use a high-trust forensic console with dark slate chrome, warm neutral canvas, calm blue interaction color, and semantic status colors. Dense information is grouped into clear cards and lists. Case IDs, snapshot hashes, and monetary values use a readable monospace treatment. The primary action per section is filled blue. Secondary actions use outlined or muted surfaces.

## Tokens

- Canvas #F4F7FB
- Surface #FFFFFF
- Surface muted #F8FAFC
- Chrome #172033
- Text #172033
- Text secondary #475569
- Border #D9E1EC
- Accent #3467D6
- Success #166534 on #DCFCE7
- Warning #92400E on #FEF3C7
- Danger #991B1B on #FEE2E2
- Base spacing 4px with 8px and 16px rhythm
- Minimum interactive target 44px

## Interaction rules

- Every async operation exposes pending, success, empty, and actionable error states.
- Snapshot conflicts explain that another change won and offer refresh.
- Posted and blocked transactions carry text labels in addition to color.
- Keyboard users can reach every case and action with visible focus.
- Mobile layouts prioritize the queue toggle, case identity, and primary review actions.
- Reduced-motion preferences disable non-essential transitions.

## Verification

Validate the mounted page at 1440x900, 1024x768, and 390x844. Verify the journey from connect through queue, workbench, discovery, investigation, evidence pin, maker feedback, checker acceptance, and SAR draft. Verify 401, 403, 428, 409, and 503 states with actionable messaging.
