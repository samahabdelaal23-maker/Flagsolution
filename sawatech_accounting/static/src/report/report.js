/** @odoo-module **/
import { Component, onWillStart, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { _t } from "@web/core/l10n/translation";

// Balance Sheet, Profit and Loss, Trial Balance and General Ledger laid out
// like the standard accounting reports: filters on top, foldable lines,
// PDF and Excel export.
export class SawaFinancialReport extends Component {
    static template = "sawatech_accounting.FinancialReport";
    static props = ["*"];

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.notification = useService("notification");
        const ctx = this.props.action?.context || {};
        this.kind = ctx.sawa_report || this.props.action?.params?.sawa_report || "bs";
        this.state = useState({
            loading: true,
            menu: false,
            options: null,
            data: null,
            unfolded: {},
            glLines: {},
            filters: { journals: [], presets: [] },
            partnerTerm: "",
            partnerResults: [],
            partnerNames: {},
        });
        this.partnerTimer = null;
        onWillStart(async () => {
            const [opts, filters] = await Promise.all([
                this.orm.call("sawa.financial.report", "sawa_default_options", [this.kind]),
                this.orm.call("sawa.financial.report", "sawa_filters", []),
            ]);
            this.state.options = opts;
            this.state.filters = filters;
            await this.load();
            // statements open with every line and account shown, like a printed statement
            if (["bs", "pl", "cf"].includes(this.kind)) {
                for (const l of this.state.data.lines.filter((l) => l.unfoldable)) {
                    this.state.unfolded[l.id] = true;
                }
            }
        });
    }

    async load() {
        this.state.loading = true;
        this.state.data = await this.orm.call("sawa.financial.report", "sawa_report", [this.kind, this.state.options]);
        this.state.glLines = {};
        for (const id of Object.keys(this.state.unfolded)) {
            const line = this.state.data.lines.find((l) => l.id === id);
            if (line && line.lazy) {
                await this.fetchGl(line);
            }
        }
        this.state.loading = false;
    }

    // ------------------------------------------------------------ lines
    get rows() {
        const out = [];
        for (const line of this.state.data?.lines || []) {
            if ((line.kind === "account" || line.kind === "move") && line.parent_id && !this.state.unfolded[line.parent_id]) {
                continue;
            }
            out.push(line);
            if (line.lazy && this.state.unfolded[line.id]) {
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
                if (line.lazy && !this.state.glLines[line.id]) {
                    await this.fetchGl(line);
                }
            }
        } else if (line.kind === "account" && line.account_id && !line.lazy) {
            this.openAccount(line.account_id);
        } else if (line.kind === "move" && line.move_id) {
            this.action.doAction({
                type: "ir.actions.act_window", res_model: "account.move", res_id: line.move_id,
                views: [[false, "form"]],
            });
        }
    }
    async fetchGl(line) {
        const method = line.lazy === "partner" ? "sawa_partner_lines" : "sawa_gl_lines";
        this.state.glLines[line.id] = await this.orm.call("sawa.financial.report", method, [
            line.lazy_id, this.state.options,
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
        if (!fold) {
            await Promise.all(this.state.data.lines.filter((l) => l.lazy && !this.state.glLines[l.id]).map((l) => this.fetchGl(l)));
        }
    }
    async openAccount(accountId) {
        const act = await this.orm.call("sawa.financial.report", "sawa_open_account", [accountId, this.state.options]);
        this.action.doAction(act);
    }
    async openUnposted() {
        const act = await this.orm.call("sawa.financial.report", "sawa_open_unposted", [this.state.options]);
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
    get isAsOf() {
        return ["bs", "aged", "aged_rec", "aged_pay"].includes(this.kind);
    }
    get isPartnerReport() {
        return ["partner_ledger", "aged", "aged_rec", "aged_pay"].includes(this.kind);
    }
    get dateLabel() {
        const o = this.state.options;
        if (!o) {
            return "";
        }
        if (this.isAsOf) {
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
    // partners
    get partnerLabel() {
        const ids = this.state.options?.partner_ids || [];
        if (!ids.length) {
            const t = this.state.options?.partner_type;
            return t === "customer" ? _t("All Customers") : t === "vendor" ? _t("All Vendors") : _t("All Partners");
        }
        if (ids.length > 2) {
            return _t("%s Partners", ids.length);
        }
        return ids.map((id) => this.state.partnerNames[id] || "...").join(", ");
    }
    get canChooseType() {
        return this.kind === "partner_ledger" || this.kind === "aged";
    }
    async openPartnerMenu() {
        this.toggleMenu("partners");
        if (this.state.menu === "partners") {
            await this.searchPartners();
        }
    }
    onPartnerInput(ev) {
        this.state.partnerTerm = ev.target.value;
        clearTimeout(this.partnerTimer);
        this.partnerTimer = setTimeout(() => this.searchPartners(), 250);
    }
    async searchPartners() {
        this.state.partnerResults = await this.orm.call("sawa.financial.report", "sawa_partner_search", [
            this.state.partnerTerm, this.state.options.partner_type,
        ]);
        for (const p of this.state.partnerResults) {
            this.state.partnerNames[p.id] = p.name;
        }
    }
    async togglePartner(p) {
        const ids = this.state.options.partner_ids;
        const i = ids.indexOf(p.id);
        if (i >= 0) {
            ids.splice(i, 1);
        } else {
            ids.push(p.id);
            this.state.partnerNames[p.id] = p.name;
        }
        this.state.unfolded = {};
        await this.load();
    }
    async allPartners() {
        this.state.options.partner_ids = [];
        await this.load();
    }
    async setPartnerType(t) {
        this.state.options.partner_type = t;
        this.state.options.partner_ids = [];
        await Promise.all([this.load(), this.searchPartners()]);
    }
    get selectedPartners() {
        return (this.state.options?.partner_ids || []).map((id) => ({ id, name: this.state.partnerNames[id] || "..." }));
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
            report_name: "sawatech_accounting.report_financial_pdf",
            report_file: "sawatech_accounting.report_financial_pdf",
            data: { kind: this.kind, options: this.state.options },
            context: {},
        });
    }
    exportXlsx() {
        const params = new URLSearchParams({ kind: this.kind, options: JSON.stringify(this.state.options) });
        window.location.href = `/sawatech_accounting/xlsx?${params.toString()}`;
    }
}

registry.category("actions").add("sawa_financial_report", SawaFinancialReport);
