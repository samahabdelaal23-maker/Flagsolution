/** @odoo-module **/
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { Component, onMounted, useRef, useState } from "@odoo/owl";

export class SawaLaundryScan extends Component {
    static template = "sawatech_laundry.Scan";
    static props = ["*"];

    setup() {
        this.orm = useService("orm");
        this.input = useRef("tag");
        this.state = useState({ tag: "", last: null, history: [] });
        onMounted(() => this.input.el && this.input.el.focus());
    }

    async submit(ev) {
        ev.preventDefault();
        const tag = this.state.tag.trim();
        if (!tag) {
            return;
        }
        const res = await this.orm.call("laundry.item", "scan", [tag]);
        this.state.last = res;
        this.state.history.unshift({ ...res, at: new Date().toLocaleTimeString() });
        this.state.history = this.state.history.slice(0, 10);
        this.state.tag = "";
        this.input.el && this.input.el.focus();
    }
}

registry.category("actions").add("sawa_laundry_scan", SawaLaundryScan);
