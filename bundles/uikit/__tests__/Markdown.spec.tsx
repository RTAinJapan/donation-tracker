import React from 'react';
import { StaticRouter } from 'react-router-dom/server';
import { render } from '@testing-library/react';

import Markdown from '../Markdown';

describe('Markdown', () => {
  const renderMarkdown = (source: string) =>
    render(
      <StaticRouter location="/">
        <Markdown>{source}</Markdown>
      </StaticRouter>,
    ).container;

  it('renders paragraphs and inline formatting', () => {
    const container = renderMarkdown('first *em* **strong** `code`\n\nsecond');

    expect(container.querySelectorAll('p').length).toBe(2);
    expect(container.querySelector('em')?.textContent).toBe('em');
    expect(container.querySelector('strong')?.textContent).toBe('strong');
    expect(container.querySelector('code')?.textContent).toBe('code');
  });

  it('renders lists', () => {
    const container = renderMarkdown('- one\n- two\n\ntext\n\n1. three');

    expect(container.querySelectorAll('ul > li').length).toBe(2);
    expect(container.querySelectorAll('ol > li').length).toBe(1);
  });

  it('renders external links in a new tab', () => {
    const link = renderMarkdown('[RTA in Japan](https://rtain.jp/)').querySelector('a');

    expect(link?.textContent).toBe('RTA in Japan');
    expect(link?.getAttribute('href')).toBe('https://rtain.jp/');
    expect(link?.getAttribute('target')).toBe('_blank');
    expect(link?.hasAttribute('node')).toBe(false);
  });

  it('unwraps elements that are not allowed', () => {
    const container = renderMarkdown('# heading\n\n![alt](https://example.com/image.png)');

    expect(container.querySelector('h1')).toBeNull();
    expect(container.querySelector('img')).toBeNull();
    expect(container.textContent).toContain('heading');
  });
});
