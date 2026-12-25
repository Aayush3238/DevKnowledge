"use client";

import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Authenticated } from "@/components/authenticated";
import { useAuth } from "@/components/providers";
import { useWorkspace } from "@/components/workspace";
import { Badge, Button, ErrorState, Input, SectionTitle } from "@/components/ui";
import { api, ApiError } from "@/lib/api";

function SettingsContent() {
  const { user } = useAuth();
  const { workspaces, current, refresh } = useWorkspace();
  const workspaceId = current?.id ?? "";
  const [name, setName] = useState("");
  const [slug, setSlug] = useState("");
  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteRole, setInviteRole] = useState("member");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const { data: members, refetch: refetchMembers } = useQuery({
    queryKey: ["members", workspaceId],
    queryFn: () => api.members(workspaceId),
    enabled: Boolean(workspaceId),
  });

  async function action(fn: () => Promise<unknown>, after?: () => void) {
    setBusy(true);
    setError(null);
    try {
      await fn();
      after?.();
    } catch (cause) {
      setError(cause instanceof ApiError ? cause.message : "Request failed.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div>
      <div className="border-b border-border pb-4">
        <p className="font-mono text-[10px] uppercase tracking-[0.2em] text-primary">settings</p>
        <h1 className="mt-2 text-2xl font-semibold tracking-tight text-foreground">Workspace & account</h1>
      </div>
      {error && <div className="mt-4"><ErrorState message={error} /></div>}

      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        <div>
          <SectionTitle>Account</SectionTitle>
          <div className="border border-border">
            {[
              ["email", user?.email ?? "—"],
              ["display name", user?.display_name ?? "—"],
              ["github oauth", user?.has_github_connection ? "connected" : "not connected"],
            ].map(([label, value]) => (
              <div key={label} className="flex justify-between border-b border-border px-3 py-2 font-mono text-xs last:border-0">
                <span className="text-muted-foreground">{label}</span>
                <span className="text-foreground">{value}</span>
              </div>
            ))}
          </div>
          {!user?.has_github_connection && (
            <button
              className="mt-3 block font-mono text-[11px] text-primary underline underline-offset-4"
              onClick={() => {
                // eslint-disable-next-line @next/next/no-location-assign-relative-destination
                window.location.href = "/api/v1/auth/github/start";
              }}
            >
              Connect GitHub →
            </button>
          )}
        </div>

        <div>
          <SectionTitle>Workspaces</SectionTitle>
          <div className="border border-border">
            {workspaces.map((workspace) => (
              <div
                key={workspace.id}
                className="flex items-center justify-between border-b border-border px-3 py-2 font-mono text-xs last:border-0"
              >
                <span className="text-foreground">{workspace.slug}</span>
                <div className="flex items-center gap-2">
                  <Badge>{workspace.role}</Badge>
                  {current?.id === workspace.id && <span className="text-[10px] text-primary">active</span>}
                </div>
              </div>
            ))}
          </div>
        </div>

        <div className="lg:col-span-2">
          <SectionTitle aside={<span className="font-mono text-[10px] text-muted-foreground">{members?.length ?? 0} members</span>}>
            Members · {current?.slug}
          </SectionTitle>
          <div className="border border-border">
            <div className="grid grid-cols-[1fr_180px_100px] border-b border-border bg-secondary/40 px-3 py-2 font-mono text-[10px] uppercase tracking-wider text-muted-foreground">
              <span>User</span>
              <span>Role</span>
              <span className="text-right">Action</span>
            </div>
            {(members ?? []).map((member) => (
              <div
                key={member.user_id}
                className="grid grid-cols-[1fr_180px_100px] items-center border-b border-border px-3 py-2 text-xs last:border-0"
              >
                <div className="min-w-0">
                  <p className="truncate text-foreground">{member.display_name}</p>
                  <p className="truncate font-mono text-[10px] text-muted-foreground">{member.email}</p>
                </div>
                {current?.role === "owner" && member.role !== "owner" ? (
                  <select
                    value={member.role}
                    disabled={busy}
                    onChange={(event) =>
                      void action(
                        () => api.updateMember(workspaceId, member.user_id, event.target.value),
                        () => void refetchMembers(),
                      )
                    }
                    className="h-7 w-28 border border-border bg-card px-2 font-mono text-[11px] text-foreground"
                  >
                    <option value="admin">admin</option>
                    <option value="member">member</option>
                    <option value="viewer">viewer</option>
                  </select>
                ) : (
                  <Badge>{member.role}</Badge>
                )}
                <div className="text-right">
                  {current?.role === "owner" && member.role !== "owner" && (
                    <Button
                      variant="ghost"
                      className="h-6"
                      disabled={busy}
                      onClick={() =>
                        void action(
                          () => api.removeMember(workspaceId, member.user_id),
                          () => void refetchMembers(),
                        )
                      }
                    >
                      Remove
                    </Button>
                  )}
                </div>
              </div>
            ))}
          </div>
          {current?.role !== "viewer" && (
            <div className="mt-3 flex flex-wrap gap-2">
              <Input
                className="max-w-xs"
                type="email"
                placeholder="member@example.com"
                value={inviteEmail}
                onChange={(event) => setInviteEmail(event.target.value)}
              />
              <select
                value={inviteRole}
                onChange={(event) => setInviteRole(event.target.value)}
                className="h-9 border border-border bg-card px-2 font-mono text-[11px] text-foreground"
              >
                <option value="admin">admin</option>
                <option value="member">member</option>
                <option value="viewer">viewer</option>
              </select>
              <Button
                disabled={busy || !inviteEmail}
                onClick={() =>
                  void action(
                    () => api.addMember(workspaceId, inviteEmail, inviteRole),
                    () => {
                      setInviteEmail("");
                      void refetchMembers();
                    },
                  )
                }
              >
                Add member
              </Button>
            </div>
          )}
        </div>

        <div className="lg:col-span-2">
          <SectionTitle>Create workspace</SectionTitle>
          <div className="flex flex-wrap gap-2">
            <Input
              className="max-w-xs"
              placeholder="Workspace name"
              value={name}
              onChange={(event) => setName(event.target.value)}
            />
            <Input
              className="max-w-xs"
              placeholder="slug"
              value={slug}
              onChange={(event) => setSlug(event.target.value)}
            />
            <Button
              disabled={busy || !name || !slug}
              onClick={() =>
                void action(
                  () => api.createWorkspace(name, slug),
                  () => {
                    setName("");
                    setSlug("");
                    refresh();
                  },
                )
              }
            >
              Create
            </Button>
          </div>
        </div>
      </div>
    </div>
  );
}

export default function SettingsPage() {
  return (
    <Authenticated>
      <SettingsContent />
    </Authenticated>
  );
}
