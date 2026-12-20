import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it, vi } from 'vitest';
import { VoiceGuide, matchingCommands } from './VoiceGuide';

describe('voice command guide', () => {
  it('matches spoken and typed numbers in either direction', () => {
    const find = (query: string) => matchingCommands(query).flatMap((group) => group.examples);
    expect(find('post 1')).toContain('Schedule post one for review in twenty-five minutes');
    expect(find('post one')).toContain('Read post 1');
    expect(find('goal 1 progress')).toContain('Set goal one progress to fifty percent');
    expect(find('MEMORY 1 come')).toContain('Where did memory one come from?');
    expect(find('25 minutes post')).toContain('Schedule post one for review in twenty-five minutes');
    expect(find('8:05 goals')).toContain('Remind me tomorrow at eight oh five AM to review my goals');
    expect(find('reschedule appointment 1')).toContain(
      'Reschedule appointment one to tomorrow at ten fifteen AM',
    );
    expect(find('post 2')).not.toContain('Schedule post one for review in twenty-five minutes');
    expect(find('   ')).toEqual(find(''));
    expect(find('missing-example')).toEqual([]);
    expect(find('spoken help')).toHaveLength(8);
    expect(find('voice commands search')).toContain('Voice commands for search');
    expect(find('search excel')).toContain('Search local files and activity for Excel');
    expect(find('reminder 4')).toContain('List reminders after reminder four');
  });

  it('preserves the draft and never invokes a command during rendering', () => {
    const prepare = vi.fn();
    const html = renderToStaticMarkup(<VoiceGuide close={vi.fn()} prepare={prepare} hasDraft />);
    expect(html).toContain('List my scheduled posts');
    expect(html).toContain('Cancel appointment number one');
    expect(html).toContain('Reschedule appointment one to tomorrow at ten fifteen AM');
    expect(html).toContain('Remind me tomorrow at eight oh five AM to review my goals');
    expect(html).toContain('Clear it before selecting an example');
    expect(html.match(/disabled=""/g)).toHaveLength(
      matchingCommands('').reduce((n, group) => n + group.examples.length, 0),
    );
    expect(prepare).not.toHaveBeenCalled();
  });
});
