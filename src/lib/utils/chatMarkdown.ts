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

// Chat messages hold model output, which a prompt injection in the analyzed code can steer.
// HTML is never tokenized: escaping it in the renderer is too late, because an inline <code>,
// <kbd>, <pre> or <script> tag switches the lexer into raw mode and the text after it is emitted
// unescaped. Links keep only http, https, mailto and relative URLs. Images show their alt text,
// since loading one would send a request without a click.
// A renderer that returns false hands the token to marked's default renderer; a tokenizer that
// returns undefined produces no token.
const chatMarked = new Marked({
	breaks: true,
	gfm: true,
	tokenizer: {
		html() {
			return undefined;
		},
		tag() {
			return undefined;
		}
	},
	renderer: {
		link({ href, tokens }) {
			return isSafeUrl(href) ? false : this.parser.parseInline(tokens);
		},
		image({ text }) {
			return escapeHtml(text);
		}
	}
});

export function renderChatMarkdown(text: string): string {
	return chatMarked.parse(text, { async: false });
}
