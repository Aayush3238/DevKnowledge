"use client";

import dynamic from "next/dynamic";

const Monaco = dynamic(() => import("@monaco-editor/react"), {
  ssr: false,
  loading: () => <div className="p-4 text-xs text-[#8b95a5]">Loading code viewer…</div>,
});

const LANGUAGES: Record<string, string> = {
  python: "python",
  javascript: "javascript",
  typescript: "typescript",
  java: "java",
  cpp: "cpp",
  go: "go",
  json: "json",
  markdown: "markdown",
  yaml: "yaml",
};

export function CodeView({
  code,
  language = "typescript",
  height = 320,
}: {
  code: string;
  language?: string | null;
  height?: number;
}) {
  return (
    <div className="border border-[#222831] bg-[#0d1014]">
      <Monaco
        height={`${height}px`}
        language={(language && LANGUAGES[language]) || "plaintext"}
        value={code}
        theme="vs-dark"
        options={{
          readOnly: true,
          minimap: { enabled: false },
          fontSize: 12,
          lineNumbersMinChars: 3,
          scrollBeyondLastLine: false,
          wordWrap: "on",
          padding: { top: 12 },
        }}
      />
    </div>
  );
}
