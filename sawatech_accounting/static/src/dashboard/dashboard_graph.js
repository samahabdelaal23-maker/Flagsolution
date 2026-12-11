/** @odoo-module **/
// Journal cards: smooth gold area for bank / cash, rounded two-tone bars for sales and bills
import { JournalDashboardGraphField } from "@web/views/fields/journal_dashboard_graph/journal_dashboard_graph_field";
import { patch } from "@web/core/utils/patch";

const GREEN = "#1565C0";
const GOLD = "#12C6EE";
const PALE = "#E7E8E1";

patch(JournalDashboardGraphField.prototype, {
    getLineChartConfig() {
        const config = super.getLineChartConfig();
        const ds = config.data.datasets[0];
        const sample = this.data[0].is_sample_data;
        ds.borderColor = sample ? "rgba(194,163,90,.25)" : GOLD;
        ds.borderWidth = 2.5;
        ds.pointRadius = 0;
        ds.pointHoverRadius = 5;
        ds.pointHoverBackgroundColor = GOLD;
        ds.backgroundColor = (ctx) => {
            const { chart } = ctx;
            const area = chart.chartArea;
            if (!area) {
                return "rgba(194,163,90,.15)";
            }
            const g = chart.ctx.createLinearGradient(0, area.top, 0, area.bottom);
            g.addColorStop(0, sample ? "rgba(194,163,90,.08)" : "rgba(194,163,90,.35)");
            g.addColorStop(1, "rgba(194,163,90,0)");
            return g;
        };
        config.options.elements.line.tension = 0.4;
        return config;
    },

    getBarChartConfig() {
        const config = super.getBarChartConfig();
        const sample = this.data[0].is_sample_data;
        const ds = config.data.datasets[0];
        ds.backgroundColor = this.data[0].values.map((pt) => {
            if (sample) {
                return PALE;
            }
            return pt.type === "past" ? GREEN : pt.type === "future" ? GOLD : PALE;
        });
        ds.borderRadius = 8;
        ds.borderSkipped = false;
        ds.maxBarThickness = 26;
        config.options.scales.x.grid = { display: false };
        config.options.scales.x.border = { display: false };
        config.options.scales.x.ticks = { ...(config.options.scales.x.ticks || {}), color: "#8892A3", font: { size: 11 } };
        return config;
    },
});
