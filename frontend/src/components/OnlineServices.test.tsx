import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it } from 'vitest';
import { OnlineNotice, ServiceSwitch } from './OnlineServices';

describe('online indicator', () => {
  it('says where the chat goes when the service is on', () => {
    const html = renderToStaticMarkup(<OnlineNotice name="OpenAI" enabled />);
    expect(html).toContain('Online');
    expect(html).toContain('OpenAI');
  });

  it('says the service is off and nothing is sent', () => {
    const html = renderToStaticMarkup(<OnlineNotice name="OpenAI" enabled={false} />);
    expect(html).toContain('OpenAI is off');
  });
});

describe('service switch', () => {
  it('shows its state to assistive technology', () => {
    const off = renderToStaticMarkup(<ServiceSwitch name="OpenAI" enabled={false} onChange={() => {}} />);
    expect(off).toContain('role="switch"');
    expect(off).toContain('aria-checked="false"');
  });
});
