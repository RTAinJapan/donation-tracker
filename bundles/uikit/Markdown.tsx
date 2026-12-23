import React from 'react';
import cn from 'classnames';
import ReactMarkdown from 'react-markdown';

import Anchor from './Anchor';

type MarkdownProps = {
  className?: cn.Argument;
  children: string;
};

// By default, we don't want to allow arbitrary markdown elements as they
// can have uncontrolled consequences. For example, embedding lots of large
// images, arbitrary HTML, and generally unwanted styles.
//
// The types defined here effectively allow users to write paragraphs of text
// with emphasized inline elements.
//
// These are HTML tag names, not markdown node types.
const DEFAULT_ALLOWED_ELEMENTS = ['br', 'p', 'em', 'strong', 'ul', 'ol', 'li', 'a', 'code'];

// `node` is the syntax tree node that react-markdown passes to every custom
// component. `Anchor` forwards unknown props to the DOM, so drop it here.
const MarkdownLink = ({ node: _node, ...props }: React.ComponentProps<typeof Anchor> & { node?: unknown }) => (
  <Anchor {...props} />
);

const DEFAULT_COMPONENTS = {
  a: MarkdownLink,
};

/**
 `Markdown` renders markdown content into a `React.ReactNode` to easily display
 rich, user-defined content. It is intended to be used _inside_ of a text
 container (e.g., `Text`, or `Header`) to inherit appropriate styling based on
 the current theme.

 This component does not explicitly define any styling for the elements it
 renders, so that consumers can freely modify it as necessary.
*/
const Markdown = (props: MarkdownProps) => {
  const { className, children } = props;

  return (
    <ReactMarkdown
      className={cn(className)}
      allowedElements={DEFAULT_ALLOWED_ELEMENTS}
      components={DEFAULT_COMPONENTS}
      unwrapDisallowed>
      {children}
    </ReactMarkdown>
  );
};

export default React.memo(Markdown);
