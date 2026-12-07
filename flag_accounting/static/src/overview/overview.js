/** @odoo-module **/
import { Component, markup, onWillStart, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { formatMonetary } from "@web/views/fields/formatters";
import { _t } from "@web/core/l10n/translation";

const TYPE_LABELS = {
    sale: "Sales", purchase: "Purchases", bank: "Bank", cash: "Cash",
    general: "Miscellaneous", credit: "Credit card",
};

// The Flag Solutions accounting overview: key figures, a six-month chart,
// a table of journals and the latest invoices.
export class FlagAccountingOverview extends Component {
    static template = "flag_accounting.Overview";
    static props = ["*"];

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.state = useState({ loading: true, data: null });
        onWillStart(() => this.load());
    }

    async load() {
        this.state.data = await this.orm.call("flag.accounting.dashboard", "flag_overview_data", []);
        this.state.loading = false;
    }

    money(v) {
        return formatMonetary(v || 0, { currencyId: this.state.data.currency_id });
    }
    typeLabel(t) {
        return _t(TYPE_LABELS[t] || t);
    }
    get chartMax() {
        const m = this.state.data.months;
        return Math.max(1, ...m.map((x) => Math.max(x.income, x.expense)));
    }
    barHeight(v) {
        return Math.max(2, Math.round((Math.max(v, 0) / this.chartMax) * 100)) + "%";
    }
    get greeting() {
        const h = new Date().getHours();
        return h < 12 ? _t("Good morning") : h < 18 ? _t("Good afternoon") : _t("Good evening");
    }

    async openKpi(what) {
        const act = await this.orm.call("flag.accounting.dashboard", "flag_open", [what]);
        if (act) {
            this.run(act, true);
        }
    }
    run(act, reload) {
        if (act && typeof act.help === "string") {
            act.help = markup(act.help); // help text comes as HTML from the server
        }
        return this.action.doAction(act, reload ? { onClose: () => this.load() } : {});
    }
    async openJournal(j) {
        this.run(await this.orm.call("account.journal", "open_action", [[j.id]]));
    }
    async newInJournal(j, ev) {
        ev.stopPropagation();
        this.run(await this.orm.call("account.journal", "action_create_new", [[j.id]]), true);
    }
    openMove(id) {
        this.action.doAction({
            type: "ir.actions.act_window", res_model: "account.move", res_id: id,
            views: [[false, "form"]],
        }, { onClose: () => this.load() });
    }
    quick(xmlid) {
        this.action.doAction(xmlid);
    }
}

registry.category("actions").add("flag_accounting_overview", FlagAccountingOverview);
