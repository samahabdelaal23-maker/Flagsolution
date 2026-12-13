/** @odoo-module **/
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { Component, onWillStart, useState } from "@odoo/owl";

export class SawaRentalDashboard extends Component {
    static template = "sawatech_car_rental.Dashboard";
    static props = ["*"];

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.state = useState({ data: null, loading: true });
        onWillStart(() => this.load());
    }

    async load() {
        this.state.loading = true;
        this.state.data = await this.orm.call("sawa.rental.contract", "get_dashboard_data", []);
        this.state.loading = false;
    }

    money(value) {
        const cur = this.state.data.currency;
        const num = (value || 0).toLocaleString(undefined, {
            minimumFractionDigits: cur.digits,
            maximumFractionDigits: cur.digits,
        });
        return cur.position === "before" ? `${cur.symbol} ${num}` : `${num} ${cur.symbol}`;
    }

    shortDate(value) {
        if (!value) {
            return "";
        }
        const d = new Date(value.replace(" ", "T") + "Z");
        return d.toLocaleString(undefined, { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" });
    }

    open(spec) {
        if (!spec) {
            return;
        }
        this.action.doAction({
            type: "ir.actions.act_window",
            name: spec.name,
            res_model: spec.res_model,
            domain: spec.domain,
            views: spec.views,
            target: "current",
        });
    }

    openContract(id) {
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: "sawa.rental.contract",
            res_id: id,
            views: [[false, "form"]],
            target: "current",
        });
    }

    newAction(xmlid) {
        this.action.doAction(xmlid, { additionalContext: {}, props: {} });
    }

    createRecord(model) {
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: model,
            views: [[false, "form"]],
            target: "current",
        });
    }

    get maxCategory() {
        const rows = this.state.data.by_category;
        return Math.max(1, ...rows.map((r) => r.amount));
    }
}

registry.category("actions").add("sawa_car_rental_dashboard", SawaRentalDashboard);
