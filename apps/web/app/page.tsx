export default function Home() {
  return (
    <main className="flex min-h-screen items-center justify-center px-6">
      <section className="w-full max-w-2xl border border-[#222831] bg-[#111418] p-10">
        <p className="text-xs uppercase tracking-[0.2em] text-[#8b95a5]">DevKnowledge / M1</p>
        <h1 className="mt-4 text-3xl font-semibold text-[#e6e9ee]">
          Repository intelligence, grounded in source.
        </h1>
        <p className="mt-4 text-sm leading-6 text-[#8b95a5]">
          The application foundation is in place. Product screens — dashboard, repository
          workspace, chat, search and architecture explorer — are implemented in later milestones.
        </p>
        <div className="mt-8 border-t border-[#222831] pt-5 text-xs text-[#8b95a5]">
          <p>API health: /health/live and /health/ready</p>
          <p className="mt-1">API docs: /docs</p>
        </div>
      </section>
    </main>
  );
}
