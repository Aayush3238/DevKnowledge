"use client";

import type { ButtonHTMLAttributes, InputHTMLAttributes, ReactNode } from "react";
import { Badge as ShadcnBadge } from "@/components/ui/badge";
import { Button as ShadcnButton } from "@/components/ui/button";
import { Card as ShadcnCard } from "@/components/ui/card";
import { Input as ShadcnInput } from "@/components/ui/input";
import { cn } from "@/lib/utils";

export function Button({
  children,
  variant = "primary",
  className = "",
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: "primary" | "ghost" | "danger" }) {
  const mapped = variant === "primary" ? "default" : variant === "ghost" ? "outline" : "destructive";
  return (
    <ShadcnButton
      variant={mapped}
      className={cn("text-xs font-medium", variant === "primary" && "font-semibold", className)}
      {...props}
    >
      {children}
    </ShadcnButton>
  );
}

export function Input(props: InputHTMLAttributes<HTMLInputElement>) {
  return <ShadcnInput className={cn("h-9", props.className)} {...props} />;
}

export function Card({ children, className = "" }: { children: ReactNode; className?: string }) {
  return (
    <ShadcnCard className={cn("rounded-none bg-card ring-0 shadow-none", className)}>
      {children}
    </ShadcnCard>
  );
}

export function Badge({
  children,
  tone = "neutral",
}: {
  children: ReactNode;
  tone?: "neutral" | "good" | "warn" | "bad";
}) {
  const tones = {
    neutral: "rounded-none border-border bg-transparent text-muted-foreground",
    good: "rounded-none border-[#2f5d45] bg-[#12231b] text-[#84d6a7]",
    warn: "rounded-none border-[#6b5524] bg-[#241d0e] text-[#e8c877]",
    bad: "rounded-none border-[#6b3030] bg-[#241313] text-[#ff9a9a]",
  };
  return (
    <ShadcnBadge
      variant="outline"
      className={cn("font-mono text-[10px] uppercase tracking-wider", tones[tone])}
    >
      {children}
    </ShadcnBadge>
  );
}

export function Spinner({ label = "Loading" }: { label?: string }) {
  return (
    <div className="flex items-center gap-2 py-8 text-xs text-muted-foreground">
      <span className="h-3 w-3 animate-spin border border-primary border-t-transparent" />
      {label}
    </div>
  );
}

export function EmptyState({ title, detail, action }: { title: string; detail: string; action?: ReactNode }) {
  return (
    <div className="flex flex-col items-start gap-3 border border-dashed border-border px-6 py-10">
      <p className="text-sm font-medium text-foreground">{title}</p>
      <p className="max-w-lg text-xs leading-5 text-muted-foreground">{detail}</p>
      {action}
    </div>
  );
}

export function ErrorState({ message, retry }: { message: string; retry?: () => void }) {
  return (
    <div className="border border-[#5a2b2b] bg-[#1b1111] px-4 py-3 text-xs text-[#ff9a9a]">
      <p>{message}</p>
      {retry && (
        <button className="mt-2 underline underline-offset-4" onClick={retry}>
          Retry
        </button>
      )}
    </div>
  );
}

export function SectionTitle({ children, aside }: { children: ReactNode; aside?: ReactNode }) {
  return (
    <div className="mb-3 flex items-center justify-between">
      <h2 className="text-xs font-semibold uppercase tracking-[0.16em] text-muted-foreground">{children}</h2>
      {aside}
    </div>
  );
}
