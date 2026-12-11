/** @odoo-module **/
import { Component, onMounted, onPatched, onWillStart, onWillUnmount, useRef, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { formatMonetary } from "@web/views/fields/formatters";
import { _t } from "@web/core/l10n/translation";

// Main branches of the tree. "nature" turns credit balances into positive amounts for display.
const CATEGORIES = [
    { key: "asset", label: _t("Assets"), hint: _t("What the company owns"), icon: "fa-cubes", color: "#4F8A63", nature: 1 },
    { key: "liability", label: _t("Liabilities"), hint: _t("What the company owes"), icon: "fa-balance-scale", color: "#B4614B", nature: -1 },
    { key: "equity", label: _t("Equity"), hint: _t("Owners' share"), icon: "fa-diamond", color: "#7B67A6", nature: -1 },
    { key: "income", label: _t("Income"), hint: _t("Money earned"), icon: "fa-line-chart", color: "#B8913E", nature: -1 },
    { key: "expense", label: _t("Expenses"), hint: _t("Money spent"), icon: "fa-shopping-basket", color: "#4F7896", nature: 1 },
    { key: "off_balance", label: _t("Off-Balance"), hint: _t("Memo accounts"), icon: "fa-eye-slash", color: "#7D8580", nature: 1 },
];

const TYPE_ORDER = [
    "asset_cash", "asset_receivable", "asset_current", "asset_prepayments", "asset_non_current", "asset_fixed",
    "liability_payable", "liability_credit_card", "liability_current", "liability_non_current",
    "equity", "equity_unaffected",
    "income", "income_other",
    "expense_direct_cost", "expense", "expense_depreciation",
    "off_balance",
];

const TYPE_ICONS = {
    asset_cash: "fa-university",
    asset_receivable: "fa-user-plus",
    asset_current: "fa-refresh",
    asset_prepayments: "fa-hourglass-half",
    asset_non_current: "fa-anchor",
    asset_fixed: "fa-industry",
    liability_payable: "fa-truck",
    liability_credit_card: "fa-credit-card",
    liability_current: "fa-clock-o",
    liability_non_current: "fa-calendar",
    equity: "fa-handshake-o",
    equity_unaffected: "fa-star",
    income: "fa-money",
    income_other: "fa-plus-circle",
    expense_direct_cost: "fa-cogs",
    expense: "fa-shopping-cart",
    expense_depreciation: "fa-level-down",
    off_balance: "fa-eye-slash",
};

const categoryOf = (type) => CATEGORIES.find((c) => type === c.key || type.startsWith(c.key + "_")) || CATEGORIES[5];

export class SawaAccountTree extends Component {
    static template = "sawatech_account_tree.Tree";
    static props = ["*"];

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.canvasRef = useRef("canvas");
        this.svgRef = useRef("svg");
        this.scrollRef = useRef("scroll");
        this.state = useState({
            loaded: false,
            search: "",
            focus: null, // category key or null for all
            showDeprecated: false,
            openTypes: {}, // type key -> true when its accounts are shown
            closedCats: {}, // category key -> true when folded
        });
        this.data = { accounts: [], type_labels: {}, currency_id: false, can_create: false };

        onWillStart(async () => {
            this.data = await this.orm.call("account.account", "sawa_tree_data", []);
            this.state.loaded = true;
        });

        this.onResize = () => this.drawBranches();
        onMounted(() => {
            window.addEventListener("resize", this.onResize);
            this.drawBranches();
            // fonts/icons can shift sizes slightly after first paint
            setTimeout(() => this.drawBranches(), 150);
        });
        onPatched(() => this.drawBranches());
        onWillUnmount(() => {
            window.removeEventListener("resize", this.onResize);
            this.stopPan();
        });
    }

    // ------------------------------------------------------------------ data
    get searching() {
        return this.state.search.trim().length > 0;
    }

    matches(acc) {
        if (!this.state.showDeprecated && acc.deprecated) {
            return false;
        }
        const q = this.state.search.trim().toLowerCase();
        if (!q) {
            return true;
        }
        return acc.code.toLowerCase().includes(q) || acc.name.toLowerCase().includes(q);
    }

    get tree() {
        const byType = {};
        for (const acc of this.data.accounts) {
            if (this.matches(acc)) {
                (byType[acc.type] = byType[acc.type] || []).push(acc);
            }
        }
        const cats = [];
        for (const cat of CATEGORIES) {
            if (this.state.focus && this.state.focus !== cat.key) {
                continue;
            }
            const types = [];
            let total = 0;
            let count = 0;
            for (const type of TYPE_ORDER) {
                if (categoryOf(type) !== cat) {
                    continue;
                }
                const accounts = byType[type] || [];
                if (!accounts.length) {
                    continue;
                }
                const sum = accounts.reduce((s, a) => s + a.balance, 0) * cat.nature;
                total += sum;
                count += accounts.length;
                types.push({
                    key: type,
                    label: this.data.type_labels[type] || type,
                    icon: TYPE_ICONS[type] || "fa-folder-o",
                    accounts,
                    total: sum,
                    open: this.searching || !!this.state.openTypes[type],
                });
            }
            if (!types.length && (this.searching || cat.key === "off_balance")) {
                continue;
            }
            cats.push({ ...cat, types, total, count, open: this.searching || !this.state.closedCats[cat.key] });
        }
        return cats;
    }

    get summary() {
        const out = [];
        for (const cat of CATEGORIES) {
            const accounts = this.data.accounts.filter(
                (a) => categoryOf(a.type) === cat && (this.state.showDeprecated || !a.deprecated)
            );
            if (!accounts.length && cat.key === "off_balance") {
                continue;
            }
            out.push({
                ...cat,
                count: accounts.length,
                total: accounts.reduce((s, a) => s + a.balance, 0) * cat.nature,
            });
        }
        return out;
    }

    get totalCount() {
        return this.data.accounts.filter((a) => this.state.showDeprecated || !a.deprecated).length;
    }

    money(value) {
        try {
            return formatMonetary(value, { currencyId: this.data.currency_id });
        } catch {
            return (Math.round(value * 100) / 100).toLocaleString();
        }
    }

    displayBalance(acc) {
        return acc.balance * categoryOf(acc.type).nature;
    }

    highlight(text) {
        // returns parts so the template can bold the matched piece
        const q = this.state.search.trim();
        if (!q) {
            return [{ text, hit: false }];
        }
        const i = text.toLowerCase().indexOf(q.toLowerCase());
        if (i < 0) {
            return [{ text, hit: false }];
        }
        return [
            { text: text.slice(0, i), hit: false },
            { text: text.slice(i, i + q.length), hit: true },
            { text: text.slice(i + q.length), hit: false },
        ];
    }

    // --------------------------------------------------------------- actions
    toggleType(key) {
        if (this.searching) {
            return;
        }
        this.state.openTypes[key] = !this.state.openTypes[key];
    }

    toggleCat(key) {
        if (this.searching) {
            return;
        }
        this.state.closedCats[key] = !this.state.closedCats[key];
    }

    setFocus(key) {
        this.state.focus = this.state.focus === key ? null : key;
    }

    expandAll() {
        this.state.closedCats = {};
        const open = {};
        for (const t of TYPE_ORDER) {
            open[t] = true;
        }
        this.state.openTypes = open;
    }

    collapseAll() {
        this.state.openTypes = {};
    }

    openAccount(acc) {
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: "account.account",
            res_id: acc.id,
            views: [[false, "form"]],
            target: "current",
        });
    }

    newAccount(typeKey) {
        const context = typeKey ? { default_account_type: typeKey } : {};
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: "account.account",
            name: _t("New Account"),
            views: [[false, "form"]],
            target: "current",
            context,
        });
    }

    openList() {
        this.action.doAction("account.action_account_form");
    }

    // ------------------------------------------------------------ scrolling
    // drag the empty background to move around the tree
    onPanStart(ev) {
        if (ev.button !== 0 || ev.target.closest(".o_ft_node, button, input, a")) {
            return;
        }
        const el = this.scrollRef.el;
        this.pan = { x: ev.clientX, y: ev.clientY, left: el.scrollLeft, top: el.scrollTop };
        el.classList.add("o_ft_panning");
        this.onPanMove = (e) => {
            el.scrollLeft = this.pan.left - (e.clientX - this.pan.x);
            el.scrollTop = this.pan.top - (e.clientY - this.pan.y);
        };
        this.onPanEnd = () => this.stopPan();
        window.addEventListener("mousemove", this.onPanMove);
        window.addEventListener("mouseup", this.onPanEnd);
        ev.preventDefault();
    }

    stopPan() {
        if (this.onPanMove) {
            window.removeEventListener("mousemove", this.onPanMove);
            window.removeEventListener("mouseup", this.onPanEnd);
            this.onPanMove = this.onPanEnd = null;
        }
        this.scrollRef.el?.classList.remove("o_ft_panning");
    }

    scrollBy(dy) {
        const el = this.scrollRef.el;
        el?.scrollBy({ top: dy * el.clientHeight * 0.8, behavior: "smooth" });
    }

    scrollToRoot() {
        const el = this.scrollRef.el;
        const root = el?.querySelector(".o_ft_root");
        if (!root) {
            return;
        }
        const r = root.getBoundingClientRect();
        const b = el.getBoundingClientRect();
        el.scrollTo({
            top: el.scrollTop + r.top - b.top - el.clientHeight / 2 + r.height / 2,
            left: 0,
            behavior: "smooth",
        });
    }

    // -------------------------------------------------------------- drawing
    drawBranches() {
        const canvas = this.canvasRef.el;
        const svg = this.svgRef.el;
        if (!canvas || !svg) {
            return;
        }
        const base = canvas.getBoundingClientRect();
        svg.setAttribute("width", canvas.scrollWidth);
        svg.setAttribute("height", canvas.scrollHeight);
        const point = (el, side) => {
            const r = el.getBoundingClientRect();
            return {
                x: (side === "right" ? r.right : r.left) - base.left,
                y: r.top + r.height / 2 - base.top,
            };
        };
        const paths = [];
        for (const parent of canvas.querySelectorAll("[data-branch-from]")) {
            const id = parent.dataset.branchFrom;
            const color = parent.dataset.color || "#5F6F66";
            const width = parent.dataset.width || 2;
            const from = point(parent, "right");
            for (const child of canvas.querySelectorAll(`[data-branch-to="${id}"]`)) {
                const to = point(child, "left");
                const dx = Math.max(24, (to.x - from.x) / 2);
                paths.push(
                    `<path d="M${from.x},${from.y} C${from.x + dx},${from.y} ${to.x - dx},${to.y} ${to.x},${to.y}" ` +
                        `stroke="${color}" stroke-width="${width}" fill="none" stroke-linecap="round" opacity="0.85"/>`
                );
                paths.push(`<circle cx="${to.x}" cy="${to.y}" r="${Math.max(2.5, width * 0.9)}" fill="${color}"/>`);
            }
        }
        svg.innerHTML = paths.join("");
    }
}

registry.category("actions").add("sawatech_account_tree", SawaAccountTree);
