import { Marked } from 'marked';

const SAFE_SCHEME = /^(?:https?|mailto):/i;

function escapeHtml(text: string): string {
	return text
		.replace(/&/g, '&amp;')
		.replace(/</g, '&lt;')
		.replace(/>/g, '&gt;')
		.replace(/"/g, '&quot;')
		.replace(/'/g, '&#39;');
}

// marked leaves character references in href, and the browser decodes "&#106;avascript:" into a
// script URL, so a relative URL may hold neither a colon nor an ampersand.
function isSafeUrl(href: string): boolean {
	return SAFE_SCHEME.test(href) || !/[:&]/.test(href);
}

// Chat messages hold model output, which a prompt injection in the analyzed code can steer, so raw
// HTML shows as text and only http, https, mailto and relative URLs become links or images.
// A renderer that returns false hands the token to marked's default renderer.
const chatMarked = new Marked({
	breaks: true,
	gfm: true,
	renderer: {
		html({ text }) {
			return escapeHtml(text);
		},
		link({ href, tokens }) {
			return isSafeUrl(href) ? false : this.parser.parseInline(tokens);
		},
		image({ href, text }) {
			return isSafeUrl(href) ? false : escapeHtml(text);
		}
	}
});

export function renderChatMarkdown(text: string): string {
	return chatMarked.parse(text, { async: false });
}
