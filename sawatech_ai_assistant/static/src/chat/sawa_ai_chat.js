/** @odoo-module **/
import { Component, markup, useRef, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { rpc } from "@web/core/network/rpc";
import { useService } from "@web/core/utils/hooks";

const escapeHtml = (s) =>
    s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");

// Very small, safe markdown: escape first, then bold, links (local only), lists, line breaks
function renderAnswer(text) {
    let html = escapeHtml(text || "");
    html = html.replace(/\*\*([^*]+)\*\*/g, "<b>$1</b>");
    html = html.replace(/\[([^\]]+)\]\((\/[^)\s]*)\)/g, (m, label, url) => {
        if (!/^\/(odoo|web)\b|^\/[A-Za-z0-9_.-]+\/action-\d+/.test(url)) {
            return label;
        }
        return `<a href="${url}" class="o_sawa_ai_link" data-url="${url}">${label}</a>`;
    });
    html = html
        .split("\n")
        .map((line) => {
            const h = line.match(/^#{1,4}\s+(.*)$/);
            if (h) {
                return `<div class="o_sawa_ai_h">${h[1]}</div>`;
            }
            return line;
        })
        .join("\n")
        .replace(/\n/g, "<br/>");
    return markup(html);
}

export class SawaAiChat extends Component {
    static template = "sawatech_ai_assistant.Chat";
    static props = {};

    setup() {
        this.action = useService("action");
        this.state = useState({ open: false, busy: false, input: "", messages: [] });
        this.listRef = useRef("list");
        this.inputRef = useRef("input");
    }

    toggle() {
        this.state.open = !this.state.open;
        if (this.state.open) {
            setTimeout(() => this.inputRef.el?.focus(), 50);
        }
    }

    clear() {
        this.state.messages = [];
    }

    currentScreen() {
        try {
            const ctrl = this.action.currentController;
            if (!ctrl) {
                return {};
            }
            return {
                title: ctrl.displayName || ctrl.action?.name || "",
                model: ctrl.action?.res_model || ctrl.props?.resModel || "",
                view_type: ctrl.view?.type || ctrl.props?.type || "",
            };
        } catch {
            return {};
        }
    }

    scrollDown() {
        setTimeout(() => {
            const el = this.listRef.el;
            if (el) {
                el.scrollTop = el.scrollHeight;
            }
        }, 30);
    }

    onKeydown(ev) {
        if (ev.key === "Enter" && !ev.shiftKey) {
            ev.preventDefault();
            this.send();
        }
    }

    async send(text) {
        const question = (text || this.state.input).trim();
        if (!question || this.state.busy) {
            return;
        }
        this.state.input = "";
        this.state.messages.push({ role: "user", content: question });
        this.state.busy = true;
        this.scrollDown();
        try {
            const history = this.state.messages
                .filter((m) => !m.error)
                .map((m) => ({ role: m.role, content: m.content }));
            const res = await rpc("/sawa_ai/ask", { messages: history, screen: this.currentScreen() });
            if (res.error) {
                this.state.messages.push({ role: "assistant", content: res.error, error: true });
            } else {
                this.state.messages.push({ role: "assistant", content: res.answer || "…" });
            }
        } catch {
            this.state.messages.push({
                role: "assistant",
                content: "Connection problem. Please try again.",
                error: true,
            });
        } finally {
            this.state.busy = false;
            this.scrollDown();
        }
    }

    render(m) {
        return m.role === "assistant" ? renderAnswer(m.content) : m.content;
    }

    onListClick(ev) {
        const a = ev.target.closest("a.o_sawa_ai_link");
        if (!a) {
            return;
        }
        const id = (a.dataset.url.match(/action-(\d+)/) || [])[1];
        if (id) {
            ev.preventDefault();
            this.action.doAction(parseInt(id), { clearBreadcrumbs: true });
        }
    }
}

registry.category("systray").add("sawatech_ai_assistant.chat", { Component: SawaAiChat }, { sequence: 999 });
