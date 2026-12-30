import type { ButtonHTMLAttributes, HTMLAttributes, PropsWithChildren } from "react";

type ButtonProps = PropsWithChildren<ButtonHTMLAttributes<HTMLButtonElement> & { variant?: "primary" | "secondary" }>;

export function Button({ variant = "primary", className = "", children, ...props }: ButtonProps) {
  return <button className={`button ${variant} ${className}`.trim()} {...props}>{children}</button>;
}

export function Badge({ tone = "neutral", children, className = "", ...props }: PropsWithChildren<HTMLAttributes<HTMLSpanElement> & { tone?: "success" | "warning" | "danger" | "neutral" }>) {
  return <span className={`badge ${tone} ${className}`.trim()} {...props}>{children}</span>;
}

export function Card({ children, className = "", ...props }: PropsWithChildren<HTMLAttributes<HTMLElement>>) {
  return <section className={`card ${className}`.trim()} {...props}>{children}</section>;
}
