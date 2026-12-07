/** @odoo-module **/
import { Component, onWillStart, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { _t } from "@web/core/l10n/translation";

// Balance Sheet, Profit and Loss, Trial Balance and General Ledger laid out
// like the standard accounting reports: filters on top, foldable lines,
// PDF and Excel export.
export class FlagFinancialReport extends Component {
    static template = "flag_accounting.FinancialReport";
    static props = ["*"];

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.notification = useService("notification");
        const ctx = this.props.action?.context || {};
        this.kind = ctx.flag_report || this.props.action?.params?.flag_report || "bs";
        this.state = useState({
            loading: true,
            menu: false,
            options: null,
            data: null,
            unfolded: {},
            glLines: {},
            filters: { journals: [], presets: [] },
        });
        onWillStart(async () => {
            const [opts, filters] = await Promise.all([
                this.orm.call("flag.financial.report", "flag_default_options", [this.kind]),
                this.orm.call("flag.financial.report", "flag_filters", []),
            ]);
            this.state.options = opts;
            this.state.filters = filters;
            await this.load();
        });
    }

    async load() {
        this.state.loading = true;
        this.state.data = await this.orm.call("flag.financial.report", "flag_report", [this.kind, this.state.options]);
        this.state.glLines = {};
        for (const id of Object.keys(this.state.unfolded)) {
            const line = this.state.data.lines.find((l) => l.id === id);
            if (line && this.kind === "gl" && line.account_id) {
                await this.fetchGl(line);
            }
        }
        this.state.loading = false;
    }

    // ------------------------------------------------------------ lines
    get rows() {
        const out = [];
        for (const line of this.state.data?.lines || []) {
            if (line.kind === "account" && line.parent_id && !this.state.unfolded[line.parent_id]) {
                continue;
            }
            out.push(line);
            if (this.kind === "gl" && line.account_id && this.state.unfolded[line.id]) {
                const gl = this.state.glLines[line.id];
                if (gl) {
                    out.push(...gl.lines);
                    if (gl.more) {
                        out.push({ id: line.id + "_more", kind: "more", level: 1, name: _t("Only the first 2000 lines are shown."), values: [] });
                    }
                } else {
                    out.push({ id: line.id + "_load", kind: "more", level: 1, name: _t("Loading..."), values: [] });
                }
            }
        }
        return out;
    }
    get hasFoldable() {
        return (this.state.data?.lines || []).some((l) => l.unfoldable);
    }
    get allUnfolded() {
        const foldable = (this.state.data?.lines || []).filter((l) => l.unfoldable);
        return foldable.length && foldable.every((l) => this.state.unfolded[l.id]);
    }
    async toggle(line) {
        if (line.unfoldable) {
            if (this.state.unfolded[line.id]) {
                delete this.state.unfolded[line.id];
            } else {
                this.state.unfolded[line.id] = true;
                if (this.kind === "gl" && line.account_id && !this.state.glLines[line.id]) {
                    await this.fetchGl(line);
                }
            }
        } else if (line.kind === "account" && line.account_id) {
            this.openAccount(line.account_id);
        } else if (line.kind === "move" && line.move_id) {
            this.action.doAction({
                type: "ir.actions.act_window", res_model: "account.move", res_id: line.move_id,
                views: [[false, "form"]],
            });
        }
    }
    async fetchGl(line) {
        this.state.glLines[line.id] = await this.orm.call("flag.financial.report", "flag_gl_lines", [
            line.account_id, this.state.options,
        ]);
    }
    async unfoldAll() {
        const fold = this.allUnfolded;
        for (const l of this.state.data.lines.filter((l) => l.unfoldable)) {
            if (fold) {
                delete this.state.unfolded[l.id];
            } else {
                this.state.unfolded[l.id] = true;
            }
        }
        if (!fold && this.kind === "gl") {
            await Promise.all(this.state.data.lines.filter((l) => l.account_id && !this.state.glLines[l.id]).map((l) => this.fetchGl(l)));
        }
    }
    async openAccount(accountId) {
        const act = await this.orm.call("flag.financial.report", "flag_open_account", [accountId, this.state.options]);
        this.action.doAction(act);
    }
    async openUnposted() {
        const act = await this.orm.call("flag.financial.report", "flag_open_unposted", [this.state.options]);
        this.action.doAction(act, { onClose: () => this.load() });
    }

    // ---------------------------------------------------------- filters
    toggleMenu(name) {
        this.state.menu = this.state.menu === name ? false : name;
    }
    closeMenu() {
        this.state.menu = false;
    }
    fmtDate(d) {
        if (!d) {
            return "";
        }
        const [y, m, day] = d.split("-");
        return `${m}/${day}/${y}`;
    }
    get dateLabel() {
        const o = this.state.options;
        if (!o) {
            return "";
        }
        if (this.kind === "bs") {
            return _t("As of %s", this.fmtDate(o.date_to));
        }
        const preset = this.state.filters.presets.find((p) => p.key === o.preset);
        return preset && o.preset !== "custom" ? preset.label : `${this.fmtDate(o.date_from)} - ${this.fmtDate(o.date_to)}`;
    }
    get journalLabel() {
        const ids = this.state.options?.journal_ids || [];
        if (!ids.length) {
            return _t("All Journals");
        }
        const names = this.state.filters.journals.filter((j) => ids.includes(j.id)).map((j) => j.code);
        return names.length > 2 ? _t("%s Journals", names.length) : names.join(", ");
    }
    get comparisonLabel() {
        const c = this.state.options?.comparison;
        return c === "previous_period" ? _t("Previous Period") : c === "previous_year" ? _t("Same Period Last Year") : _t("Comparison");
    }
    async setPreset(p) {
        Object.assign(this.state.options, { preset: p.key, date_from: p.from, date_to: p.to });
        this.closeMenu();
        await this.load();
    }
    async setDate(field, ev) {
        if (!ev.target.value) {
            return;
        }
        this.state.options[field] = ev.target.value;
        this.state.options.preset = "custom";
        await this.load();
    }
    async setComparison(value) {
        this.state.options.comparison = value;
        this.closeMenu();
        await this.load();
    }
    async toggleJournal(j) {
        const ids = this.state.options.journal_ids;
        const i = ids.indexOf(j.id);
        if (i >= 0) {
            ids.splice(i, 1);
        } else {
            ids.push(j.id);
        }
        await this.load();
    }
    async allJournals() {
        this.state.options.journal_ids = [];
        await this.load();
    }
    async toggleOption(name) {
        this.state.options[name] = !this.state.options[name];
        await this.load();
    }

    // ----------------------------------------------------------- export
    printPdf() {
        this.action.doAction({
            type: "ir.actions.report",
            report_type: "qweb-pdf",
            report_name: "flag_accounting.report_financial_pdf",
            report_file: "flag_accounting.report_financial_pdf",
            data: { kind: this.kind, options: this.state.options },
            context: {},
        });
    }
    exportXlsx() {
        const params = new URLSearchParams({ kind: this.kind, options: JSON.stringify(this.state.options) });
        window.location.href = `/flag_accounting/xlsx?${params.toString()}`;
    }
}

registry.category("actions").add("flag_financial_report", FlagFinancialReport);
