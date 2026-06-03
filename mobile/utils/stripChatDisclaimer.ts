/** Remove investment disclaimer paragraphs the model may append to chat answers. */

const TRAILING_DISCLAIMER_RE =
  /\n*\s*Sources may include[\s\S]*?not investment advice\.?\s*$/i;

const TRAILING_SHORT_RE = /\n*\s*This is not investment advice\.?\s*$/i;

export function stripChatDisclaimer(text: string): string {
  let result = text;
  let prev = '';
  while (result !== prev) {
    prev = result;
    result = result.replace(TRAILING_DISCLAIMER_RE, '').replace(TRAILING_SHORT_RE, '');
  }
  return result.trimEnd();
}
