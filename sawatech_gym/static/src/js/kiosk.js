/** @odoo-module **/
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { Component, onMounted, useRef, useState } from "@odoo/owl";

export class SawaGymKiosk extends Component {
    static template = "sawatech_gym.Kiosk";
    static props = ["*"];

    setup() {
        this.orm = useService("orm");
        this.input = useRef("code");
        this.state = useState({ code: "", result: null, busy: false, history: [] });
        onMounted(() => this.focus());
    }

    focus() {
        if (this.input.el) {
            this.input.el.focus();
        }
    }

    async submit(ev) {
        if (ev) {
            ev.preventDefault();
        }
        const code = this.state.code.trim();
        if (!code || this.state.busy) {
            return;
        }
        this.state.busy = true;
        try {
            const res = await this.orm.call("gym.checkin", "kiosk_checkin", [code]);
            this.state.result = res;
            this.state.history.unshift({ ...res, time: new Date().toLocaleTimeString() });
            this.state.history = this.state.history.slice(0, 8);
        } finally {
            this.state.busy = false;
            this.state.code = "";
            this.focus();
        }
    }
}

registry.category("actions").add("sawa_gym_kiosk", SawaGymKiosk);
