import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it, vi } from 'vitest';
import { MemoryEntry } from './SavedMemories';

const entry = { id: 21, fact: 'Tea & coffee', timestamp: 1750000000 };

describe('memory review', () => {
  it('does not infer a source or creation date from an older server', () => {
    const html = renderToStaticMarkup(<MemoryEntry entry={entry} hasDraft={false} prepare={vi.fn()} />);
    expect(html).toContain('Original source unknown');
    expect(html).toContain('Last recorded');
    expect(html).not.toContain('Approved save');
    expect(html).toContain('Tea &amp; coffee');
  });

  it('shows the original save and latest edit separately', () => {
    const html = renderToStaticMarkup(
      <MemoryEntry entry={{ ...entry, source: 'approved_edit', created_at: 1700000000 }}
        hasDraft={false} prepare={vi.fn()} />
    );
    expect(html).toContain('Approved save');
    expect(html).toContain(new Date(1700000000000).toLocaleString());
    expect(html).toContain('Approved edit');
    expect(html).toContain(new Date(entry.timestamp * 1000).toLocaleString());
    expect(html).toContain('Edit memory 21');
    expect(html).toContain('Delete memory 21');
  });

  it('keeps a legacy origin unknown after an edit and protects unsent text', () => {
    const html = renderToStaticMarkup(
      <MemoryEntry entry={{ ...entry, source: 'approved_edit', created_at: null }}
        hasDraft prepare={vi.fn()} />
    );
    expect(html).toContain('Original source unknown');
    expect(html).toContain('Approved edit');
    expect(html).not.toContain('Approved save');
    expect(html.match(/disabled=""/g)).toHaveLength(2);
  });
});
