/** @odoo-module **/
import { Component, onWillStart, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { _t } from "@web/core/l10n/translation";

// One Sawa overview screen used by every app: figures, a six-month chart,
// the latest records and shortcuts. What it shows comes from the server.
export class SawaAppDashboard extends Component {
    static template = "sawatech_dashboards.AppDashboard";
    static props = ["*"];

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        const ctx = this.props.action?.context || {};
        this.key = ctx.sawa_dashboard;
        this.state = useState({ loading: true, data: null });
        onWillStart(() => this.load());
    }

    async load() {
        this.state.data = await this.orm.call("sawa.app.dashboard", "sawa_dashboard_data", [this.key]);
        this.state.loading = false;
    }
    get greeting() {
        const h = new Date().getHours();
        return h < 12 ? _t("Good morning") : h < 18 ? _t("Good afternoon") : _t("Good evening");
    }
    get chartMax() {
        const pts = this.state.data.chart?.points || [];
        return Math.max(1, ...pts.map((p) => p.value));
    }
    barHeight(v) {
        return Math.max(2, Math.round((Math.max(v, 0) / this.chartMax) * 100)) + "%";
    }
    async openKpi(k) {
        const act = await this.orm.call("sawa.app.dashboard", "sawa_dashboard_open", [this.key, k.index]);
        if (act) {
            this.action.doAction(act, { onClose: () => this.load() });
        }
    }
    async quick(q) {
        this.action.doAction(q.xmlid);
    }
    openRecord(row) {
        this.action.doAction({
            type: "ir.actions.act_window", res_model: this.state.data.recent.model, res_id: row.id,
            views: [[false, "form"]],
        }, { onClose: () => this.load() });
    }
}

registry.category("actions").add("sawa_app_dashboard", SawaAppDashboard);
