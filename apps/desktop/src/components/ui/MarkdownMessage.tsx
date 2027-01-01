import React, { useState } from 'react';
import { Copy, Check, ExternalLink, Globe } from 'lucide-react';

interface MarkdownMessageProps {
  content: string;
  onNavigateBrowser?: (url: string) => void;
}

export function MarkdownMessage({ content, onNavigateBrowser }: MarkdownMessageProps) {
  // Split into code blocks and non-code blocks
  const parts = content.split(/(```[\s\S]*?```)/g);

  return (
    <div className="markdown-body space-y-2 leading-relaxed text-[13px] sm:text-[14px] text-[var(--text-primary)]">
      {parts.map((part, index) => {
        if (!part) return null;

        // Code block
        if (part.startsWith('```') && part.endsWith('```')) {
          const match = part.match(/^```(\w*)\n?([\s\S]*?)```$/);
          const lang = match ? match[1] : '';
          const code = match ? match[2] : part.slice(3, -3);
          return <CodeBlock key={index} code={code.trimEnd()} lang={lang} />;
        }

        // Standard text blocks (headings, lists, paragraphs)
        return (
          <TextBlock
            key={index}
            text={part}
            onNavigateBrowser={onNavigateBrowser}
          />
        );
      })}
    </div>
  );
}

function CodeBlock({ code, lang }: { code: string; lang?: string }) {
  const [copied, setCopied] = useState(false);

  const handleCopy = () => {
    navigator.clipboard.writeText(code);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  return (
    <div className="my-2.5 rounded-[var(--radius-sm)] border border-[var(--border-subtle)] bg-[var(--bg-card)] overflow-hidden shadow-xs">
      <div className="flex items-center justify-between px-3 py-1.5 bg-[var(--bg-surface)] border-b border-[var(--border-subtle)] text-[11px] font-mono text-[var(--text-muted)] select-none">
        <span className="font-semibold text-[var(--text-secondary)]">{lang || 'text'}</span>
        <button
          onClick={handleCopy}
          className="flex items-center gap-1 hover:text-[var(--text-primary)] transition-colors p-0.5 rounded"
          title="Copy code"
        >
          {copied ? <Check size={12} className="text-emerald-400" /> : <Copy size={12} />}
          <span>{copied ? 'Copied' : 'Copy'}</span>
        </button>
      </div>
      <pre className="p-3 overflow-x-auto font-mono text-[12px] leading-relaxed text-[var(--text-primary)]">
        <code>{code}</code>
      </pre>
    </div>
  );
}

function TextBlock({
  text,
  onNavigateBrowser
}: {
  text: string;
  onNavigateBrowser?: (url: string) => void;
}) {
  const lines = text.split('\n');
  const elements: React.ReactNode[] = [];

  let currentList: { type: 'ul' | 'ol'; items: React.ReactNode[] } | null = null;

  const flushList = () => {
    if (currentList) {
      if (currentList.type === 'ul') {
        elements.push(
          <ul key={`list-${elements.length}`} className="my-2 space-y-1 pl-4 list-disc marker:text-[var(--accent-primary)]">
            {currentList.items.map((item, idx) => (
              <li key={idx} className="text-[13px] sm:text-[14px] leading-relaxed">
                {item}
              </li>
            ))}
          </ul>
        );
      } else {
        elements.push(
          <ol key={`list-${elements.length}`} className="my-2 space-y-1 pl-5 list-decimal marker:text-[var(--accent-primary)] marker:font-semibold">
            {currentList.items.map((item, idx) => (
              <li key={idx} className="text-[13px] sm:text-[14px] leading-relaxed">
                {item}
              </li>
            ))}
          </ol>
        );
      }
      currentList = null;
    }
  };

  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    const trimmed = line.trim();

    if (!trimmed) {
      flushList();
      continue;
    }

    // Headings
    if (trimmed.startsWith('### ')) {
      flushList();
      elements.push(
        <h3 key={`h3-${i}`} className="text-[14px] sm:text-[15px] font-semibold text-[var(--accent-primary)] mt-3 mb-1.5 flex items-center gap-1.5">
          {renderInline(trimmed.slice(4), onNavigateBrowser)}
        </h3>
      );
      continue;
    }
    if (trimmed.startsWith('## ')) {
      flushList();
      elements.push(
        <h2 key={`h2-${i}`} className="text-[15px] sm:text-[16px] font-bold text-[var(--text-primary)] mt-4 mb-2">
          {renderInline(trimmed.slice(3), onNavigateBrowser)}
        </h2>
      );
      continue;
    }
    if (trimmed.startsWith('# ')) {
      flushList();
      elements.push(
        <h1 key={`h1-${i}`} className="text-[16px] sm:text-[18px] font-bold text-[var(--text-primary)] mt-4 mb-2 border-b border-[var(--border-subtle)] pb-1">
          {renderInline(trimmed.slice(2), onNavigateBrowser)}
        </h1>
      );
      continue;
    }

    // Blockquote
    if (trimmed.startsWith('> ')) {
      flushList();
      elements.push(
        <blockquote key={`quote-${i}`} className="border-l-2 border-[var(--accent-primary)] pl-3 my-2 text-[var(--text-secondary)] italic bg-[var(--bg-surface)] py-1.5 rounded-r">
          {renderInline(trimmed.slice(2), onNavigateBrowser)}
        </blockquote>
      );
      continue;
    }

    // Unordered List (- or *)
    if (/^[-*]\s+/.test(trimmed)) {
      const content = trimmed.replace(/^[-*]\s+/, '');
      if (!currentList || currentList.type !== 'ul') {
        flushList();
        currentList = { type: 'ul', items: [] };
      }
      currentList.items.push(renderInline(content, onNavigateBrowser));
      continue;
    }

    // Ordered List (1. 2. etc)
    const numMatch = trimmed.match(/^(\d+)\.\s+(.*)/);
    if (numMatch) {
      if (!currentList || currentList.type !== 'ol') {
        flushList();
        currentList = { type: 'ol', items: [] };
      }
      currentList.items.push(renderInline(numMatch[2], onNavigateBrowser));
      continue;
    }

    // Standard paragraph line
    flushList();
    elements.push(
      <p key={`p-${i}`} className="my-1.5 leading-relaxed">
        {renderInline(line, onNavigateBrowser)}
      </p>
    );
  }

  flushList();

  return <>{elements}</>;
}

function renderInline(text: string, onNavigateBrowser?: (url: string) => void): React.ReactNode[] {
  // Regex parsing: markdown links [title](url), inline code `code`, bold **bold**, italic *italic*
  const tokenRegex = /(\[.*?\]\(https?:\/\/[^\s)]+\)|`[^`]+`|\*\*[^*]+\*\*|\*[^*]+\*)/g;
  const parts = text.split(tokenRegex);

  return parts.map((part, idx) => {
    if (!part) return null;

    // Link: [text](url)
    const linkMatch = part.match(/^\[(.*?)\]\((https?:\/\/[^\s)]+)\)$/);
    if (linkMatch) {
      const linkText = linkMatch[1];
      const linkUrl = linkMatch[2];
      return (
        <a
          key={idx}
          href={linkUrl}
          onClick={(e) => {
            if (onNavigateBrowser) {
              e.preventDefault();
              onNavigateBrowser(linkUrl);
            }
          }}
          className="text-[var(--accent-primary)] hover:underline inline-flex items-center gap-1 font-medium bg-[var(--accent-subtle)]/40 hover:bg-[var(--accent-subtle)] px-1.5 py-0.5 rounded transition-colors cursor-pointer"
          title={`Open in Syntha Browser: ${linkUrl}`}
        >
          <Globe size={11} className="shrink-0 text-[var(--accent-primary)]" />
          <span>{linkText}</span>
          <ExternalLink size={10} className="shrink-0 opacity-70" />
        </a>
      );
    }

    // Inline code: `code`
    if (part.startsWith('`') && part.endsWith('`') && part.length >= 2) {
      return (
        <code
          key={idx}
          className="px-1.5 py-0.5 mx-0.5 rounded bg-[var(--bg-card)] border border-[var(--border-subtle)] font-mono text-[12px] text-[var(--accent-primary)]"
        >
          {part.slice(1, -1)}
        </code>
      );
    }

    // Bold: **text**
    if (part.startsWith('**') && part.endsWith('**') && part.length >= 4) {
      return (
        <strong key={idx} className="font-semibold text-[var(--text-primary)]">
          {part.slice(2, -2)}
        </strong>
      );
    }

    // Italic: *text*
    if (part.startsWith('*') && part.endsWith('*') && part.length >= 2) {
      return (
        <em key={idx} className="italic text-[var(--text-secondary)]">
          {part.slice(1, -1)}
        </em>
      );
    }

    return part;
  });
}
