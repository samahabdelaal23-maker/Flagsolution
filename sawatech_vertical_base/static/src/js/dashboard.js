/** @odoo-module **/
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { Component, onWillStart, useState } from "@odoo/owl";

export class SawaVerticalDashboard extends Component {
    static template = "sawatech_vertical_base.Dashboard";
    static props = ["*"];

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        const ctx = (this.props.action && this.props.action.context) || {};
        this.model = ctx.dashboard_model;
        this.state = useState({ data: null });
        onWillStart(() => this.load());
    }

    async load() {
        this.state.data = await this.orm.call(this.model, "get_sawa_dashboard", []);
    }

    fmt(value, money) {
        if (!money) {
            return value;
        }
        const cur = this.state.data.currency;
        const num = (value || 0).toLocaleString(undefined, {
            minimumFractionDigits: cur.digits,
            maximumFractionDigits: cur.digits,
        });
        return cur.position === "before" ? `${cur.symbol} ${num}` : `${num} ${cur.symbol}`;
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
            context: spec.context || {},
            target: "current",
        });
    }

    openRecord(row) {
        if (!row.model) {
            return;
        }
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: row.model,
            res_id: row.id,
            views: [[false, "form"]],
            target: "current",
        });
    }

    create(q) {
        if (q.action) {
            this.action.doAction(q.action);
            return;
        }
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: q.model,
            views: [[false, "form"]],
            context: q.context || {},
            target: "current",
        });
    }

    barWidth(row) {
        const rows = this.state.data.bars.rows;
        const max = Math.max(1, ...rows.map((r) => r.amount));
        return Math.round((100 * row.amount) / max);
    }
}

registry.category("actions").add("sawa_vertical_dashboard", SawaVerticalDashboard);
