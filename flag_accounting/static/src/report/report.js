/** @odoo-module **/
import { Component, onWillStart, useRef, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { formatMonetary } from "@web/views/fields/formatters";
import { _t } from "@web/core/l10n/translation";

const SECTION_ORDER = ["asset", "liability", "equity", "income", "expense", "off_balance"];

// Balance Sheet, Profit and Loss, Trial Balance and General Ledger on screen,
// grouped like the chart of accounts (1 > 11 > 111 > accounts).
export class FlagFinancialReport extends Component {
    static template = "flag_accounting.FinancialReport";
    static props = ["*"];

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.reportRef = useRef("report");
        const ctx = this.props.action?.context || {};
        this.kind = ctx.flag_report || this.props.action?.params?.flag_report || "bs";
        this.state = useState({
            loading: true,
            dateFrom: "",
            dateTo: "",
            preset: "year",
            includeDraft: false,
            hideZero: true,
            open: {},
            lines: {}, // account id -> {loading, lines, more}
        });
        this.data = null;
        this.presets = [];
        onWillStart(async () => {
            this.presets = await this.orm.call("flag.financial.report", "flag_date_presets", []);
            const year = this.presets.find((p) => p.key === "year");
            this.state.dateFrom = year.from;
            this.state.dateTo = year.to;
            await this.load(true);
        });
    }

    get isStatement() {
        return this.kind === "bs" || this.kind === "pl";
    }

    async load(first = false) {
        this.state.loading = true;
        this.data = await this.orm.call("flag.financial.report", "flag_report_data", [
            this.kind,
            this.state.dateFrom,
            this.state.dateTo,
            this.state.includeDraft,
        ]);
        if (first) {
            const open = {};
            for (const g of this.data.groups) {
                open["g" + g.id] = true;
            }
            for (const s of SECTION_ORDER) {
                open["s" + s] = true;
            }
            this.state.open = open;
        }
        this.state.lines = {};
        this.state.loading = false;
    }

    // ---------------------------------------------------------------- filters
    applyPreset(p) {
        this.state.preset = p.key;
        this.state.dateFrom = p.from;
        this.state.dateTo = p.to;
        this.load();
    }

    onDateChange() {
        this.state.preset = "custom";
        if (this.state.dateFrom && this.state.dateTo) {
            this.load();
        }
    }

    toggleDraft() {
        this.state.includeDraft = !this.state.includeDraft;
        this.load();
    }

    // ------------------------------------------------------------------ rows
    sign(acc) {
        const sec = (this.data.sections || []).find((s) => s.key === acc.section);
        return sec ? sec.sign : 1;
    }

    shown(acc) {
        const cols = this.data.columns.map((c) => c.key);
        return !this.state.hideZero || cols.some((k) => Math.abs(acc.values[k] || 0) > 0.0001);
    }

    accountValues(acc) {
        const out = {};
        const s = this.sign(acc);
        for (const c of this.data.columns) {
            out[c.key] = (acc.values[c.key] || 0) * (this.isStatement ? s : 1);
        }
        return out;
    }

    addInto(target, values) {
        for (const k in values) {
            target[k] = (target[k] || 0) + values[k];
        }
    }

    get model() {
        const data = this.data;
        const groups = {};
        for (const g of data.groups) {
            groups[g.id] = { ...g, children: [], accounts: [], values: {}, count: 0 };
        }
        const roots = [];
        for (const g of Object.values(groups)) {
            if (g.parent_id && groups[g.parent_id]) {
                groups[g.parent_id].children.push(g);
            } else {
                roots.push(g);
            }
        }
        const orphans = {};
        const sectionTotals = {};
        for (const acc of data.accounts) {
            if (!this.shown(acc)) {
                continue;
            }
            const values = this.accountValues(acc);
            const item = { ...acc, shownValues: values };
            this.addInto((sectionTotals[acc.section] = sectionTotals[acc.section] || {}), values);
            if (acc.group_id && groups[acc.group_id]) {
                groups[acc.group_id].accounts.push(item);
            } else {
                (orphans[acc.section] = orphans[acc.section] || []).push(item);
            }
        }
        const total = (g) => {
            for (const c of g.children) {
                total(c);
                this.addInto(g.values, c.values);
                g.count += c.count;
            }
            for (const a of g.accounts) {
                this.addInto(g.values, a.shownValues);
                g.count += 1;
            }
        };
        roots.forEach(total);
        return { roots: roots.filter((g) => g.count), orphans, sectionTotals };
    }

    get rows() {
        if (!this.data) {
            return [];
        }
        const { roots, orphans } = this.model;
        const rows = [];
        const pushAccount = (a, level) => {
            const open = this.kind === "gl" && !!this.state.open["a" + a.id];
            rows.push({ kind: "account", key: "a" + a.id, account: a, level, values: a.shownValues, open });
            if (open) {
                const info = this.state.lines[a.id];
                if (!info || info.loading) {
                    rows.push({ kind: "note", key: "l" + a.id, level: level + 1, text: _t("Loading…") });
                } else {
                    let running = a.values.opening || 0;
                    for (const l of info.lines) {
                        running += l.balance;
                        rows.push({ kind: "line", key: "m" + l.id, line: l, level: level + 1, running });
                    }
                    if (!info.lines.length) {
                        rows.push({ kind: "note", key: "l" + a.id, level: level + 1, text: _t("No entries in this period.") });
                    }
                    if (info.more) {
                        rows.push({ kind: "note", key: "x" + a.id, level: level + 1, text: _t("Only the first 1000 entries are shown.") });
                    }
                }
            }
        };
        const pushGroup = (g, level) => {
            if (!g.count) {
                return;
            }
            const open = !!this.state.open["g" + g.id];
            rows.push({ kind: "group", key: "g" + g.id, group: g, level, values: g.values, open });
            if (!open) {
                return;
            }
            for (const c of g.children) {
                pushGroup(c, level + 1);
            }
            for (const a of g.accounts) {
                pushAccount(a, level + 1);
            }
        };
        roots.forEach((g) => pushGroup(g, 0));
        for (const sec of SECTION_ORDER) {
            const list = orphans[sec];
            if (!list || !list.length) {
                continue;
            }
            const values = {};
            list.forEach((a) => this.addInto(values, a.shownValues));
            const label = (this.data.sections.find((s) => s.key === sec) || {}).label || _t("Other accounts");
            const open = !!this.state.open["s" + sec];
            rows.push({
                kind: "group", key: "s" + sec, level: 0, values, open,
                group: { id: "s" + sec, code: "", name: label, count: list.length },
            });
            if (open) {
                list.forEach((a) => pushAccount(a, 1));
            }
        }
        return rows;
    }

    get summary() {
        if (!this.data) {
            return [];
        }
        const t = this.model.sectionTotals;
        const v = (sec) => (t[sec] && t[sec].balance) || 0;
        if (this.kind === "bs") {
            const assets = v("asset");
            const liab = v("liability");
            const equity = v("equity");
            const out = [
                { label: _t("Total Assets"), value: assets, strong: true },
                { label: _t("Total Liabilities"), value: liab },
                { label: _t("Total Equity"), value: equity },
                { label: _t("Total Liabilities and Equity"), value: liab + equity, strong: true },
            ];
            if (Math.abs(assets - liab - equity) > 0.01) {
                out.push({ label: _t("Difference"), value: assets - liab - equity, warn: true });
            }
            return out;
        }
        if (this.kind === "pl") {
            const income = v("income");
            const expense = v("expense");
            return [
                { label: _t("Total Revenue"), value: income },
                { label: _t("Total Expenses"), value: expense },
                { label: income - expense >= 0 ? _t("Net Profit") : _t("Net Loss"), value: income - expense, strong: true, profit: true },
            ];
        }
        return [];
    }

    get grandTotal() {
        if (this.isStatement || !this.data) {
            return null;
        }
        const out = {};
        for (const values of Object.values(this.model.sectionTotals)) {
            this.addInto(out, values);
        }
        return out;
    }

    money(v) {
        if (!v) {
            return this.kind === "bs" || this.kind === "pl" ? this.fmt(0) : "";
        }
        return this.fmt(v);
    }

    fmt(v) {
        try {
            return formatMonetary(v, { currencyId: this.data.currency_id });
        } catch {
            return (Math.round(v * 100) / 100).toLocaleString();
        }
    }

    // -------------------------------------------------------------- actions
    toggleRow(row) {
        if (row.kind === "group") {
            const key = typeof row.group.id === "string" ? row.group.id : "g" + row.group.id;
            this.state.open[key] = !this.state.open[key];
        } else if (row.kind === "account") {
            if (this.kind === "gl") {
                this.toggleLines(row.account);
            } else {
                this.openItems(row.account);
            }
        } else if (row.kind === "line") {
            this.action.doAction({
                type: "ir.actions.act_window",
                res_model: "account.move",
                res_id: row.line.move_id,
                views: [[false, "form"]],
            });
        }
    }

    async toggleLines(acc) {
        const key = "a" + acc.id;
        this.state.open[key] = !this.state.open[key];
        if (this.state.open[key] && !this.state.lines[acc.id]) {
            this.state.lines[acc.id] = { loading: true, lines: [] };
            const res = await this.orm.call("flag.financial.report", "flag_report_lines", [
                acc.id, this.state.dateFrom, this.state.dateTo, this.state.includeDraft,
            ]);
            this.state.lines[acc.id] = { loading: false, ...res };
        }
    }

    openItems(acc) {
        if (typeof acc.id !== "number") {
            return;
        }
        const domain = [["account_id", "=", acc.id], ["date", "<=", this.state.dateTo]];
        if (this.kind !== "bs") {
            domain.push(["date", ">=", this.state.dateFrom]);
        }
        domain.push(["parent_state", "in", this.state.includeDraft ? ["posted", "draft"] : ["posted"]]);
        this.action.doAction({
            type: "ir.actions.act_window",
            name: `${acc.code} ${acc.name}`,
            res_model: "account.move.line",
            views: [[false, "list"], [false, "form"]],
            domain,
        });
    }

    expandAll() {
        const open = { ...this.state.open };
        for (const g of this.data.groups) {
            open["g" + g.id] = true;
        }
        for (const s of SECTION_ORDER) {
            open["s" + s] = true;
        }
        this.state.open = open;
    }

    collapseAll() {
        this.state.open = {};
    }

    printReport() {
        const el = this.reportRef.el;
        if (!el) {
            return;
        }
        const frame = document.createElement("iframe");
        frame.style.cssText = "position:fixed;right:0;bottom:0;width:0;height:0;border:0;";
        document.body.appendChild(frame);
        const doc = frame.contentDocument;
        const styles = [...document.querySelectorAll('link[rel="stylesheet"], style')]
            .map((n) => n.outerHTML)
            .join("");
        doc.open();
        doc.write(
            `<!DOCTYPE html><html><head><meta charset="utf-8"><title>${this.data.title}</title>${styles}</head>` +
                `<body class="o_flag_report_print">${el.outerHTML}</body></html>`
        );
        doc.close();
        setTimeout(() => {
            frame.contentWindow.focus();
            frame.contentWindow.print();
            setTimeout(() => frame.remove(), 1000);
        }, 700);
    }

    exportCsv() {
        const cols = this.data.columns;
        const esc = (s) => `"${String(s ?? "").replace(/"/g, '""')}"`;
        const lines = [[_t("Code"), _t("Name"), ...cols.map((c) => c.label)].map(esc).join(",")];
        for (const r of this.rows) {
            if (r.kind === "group") {
                lines.push([r.group.code, r.group.name, ...cols.map((c) => (r.values[c.key] || 0).toFixed(3))].map(esc).join(","));
            } else if (r.kind === "account") {
                lines.push([r.account.code, r.account.name, ...cols.map((c) => (r.values[c.key] || 0).toFixed(3))].map(esc).join(","));
            }
        }
        for (const s of this.summary) {
            lines.push(["", s.label, s.value.toFixed(3)].map(esc).join(","));
        }
        const blob = new Blob(["﻿" + lines.join("\n")], { type: "text/csv;charset=utf-8" });
        const a = document.createElement("a");
        a.href = URL.createObjectURL(blob);
        a.download = `${this.data.title} ${this.state.dateTo}.csv`;
        a.click();
        setTimeout(() => URL.revokeObjectURL(a.href), 2000);
    }
}

registry.category("actions").add("flag_financial_report", FlagFinancialReport);
