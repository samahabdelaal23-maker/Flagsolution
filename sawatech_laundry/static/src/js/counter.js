/** @odoo-module **/
// Counter screen: tap a service, tap garment pictures, choose the customer, save. Built for staff who
// read little: big pictures, colours and numbers do the talking.
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { _t } from "@web/core/l10n/translation";
import { Component, onWillStart, useState } from "@odoo/owl";

export class SawaLaundryCounter extends Component {
    static template = "sawatech_laundry.Counter";
    static props = ["*"];

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.notification = useService("notification");
        this.state = useState({
            data: null, service: null, category: "all", lines: [], speed: "normal", paidNow: false, payMethod: "cash",
            partner: null, customerOpen: false, query: "", results: [], newName: "", newPhone: "",
            saving: false, done: null,
        });
        onWillStart(async () => {
            const data = await this.orm.call("laundry.order", "counter_data", []);
            this.state.data = data;
            this.state.service = data.services.length ? data.services[0].id : null;
        });
    }

    // ------------------------------------------------------------ helpers
    money(v) {
        const c = this.state.data.currency;
        const n = (v || 0).toFixed(c.digits);
        return c.position === "before" ? `${c.symbol} ${n}` : `${n} ${c.symbol}`;
    }
    price(typeId, serviceId) {
        const p = (this.state.data.prices[typeId] || {})[serviceId];
        return p ? p[this.state.speed] : null;
    }
    get service() {
        return this.state.data.services.find((s) => s.id === this.state.service);
    }
    get types() {
        const c = this.state.category;
        return this.state.data.types.filter((t) => c === "all" || t.category === c);
    }
    countFor(typeId) {
        const l = this.state.lines.find((l) => l.typeId === typeId && l.serviceId === this.state.service);
        return l ? l.qty : 0;
    }
    lineInfo(l) {
        const t = this.state.data.types.find((x) => x.id === l.typeId);
        const s = this.state.data.services.find((x) => x.id === l.serviceId);
        const unit = this.price(l.typeId, l.serviceId) || 0;
        return { type: t, service: s, unit, total: unit * l.qty };
    }
    get total() {
        return this.state.lines.reduce((sum, l) => sum + this.lineInfo(l).total, 0);
    }
    get pieces() {
        return this.state.lines.reduce((sum, l) => sum + l.qty, 0);
    }
    get canSave() {
        return this.pieces > 0 && (this.state.partner || this.state.newName.trim()) && !this.state.saving;
    }

    // ------------------------------------------------------------ taps
    pickService(id) {
        this.state.service = id;
    }
    pickCategory(key) {
        this.state.category = key;
    }
    addType(t) {
        if (this.price(t.id, this.state.service) === null) {
            this.notification.add(_t("This garment has no price for this service. Add it in the price list."),
                { type: "warning" });
            return;
        }
        const l = this.state.lines.find((l) => l.typeId === t.id && l.serviceId === this.state.service);
        if (l) {
            l.qty += 1;
        } else {
            this.state.lines.push({ typeId: t.id, serviceId: this.state.service, qty: 1 });
        }
    }
    plus(l) {
        l.qty += 1;
    }
    minus(l) {
        l.qty -= 1;
        if (l.qty <= 0) {
            this.state.lines.splice(this.state.lines.indexOf(l), 1);
        }
    }
    clearAll() {
        Object.assign(this.state, { lines: [], partner: null, newName: "", newPhone: "", query: "", results: [],
            speed: "normal", paidNow: false, payMethod: "cash", customerOpen: false });
    }

    // ------------------------------------------------------------ customer
    openCustomer() {
        this.state.customerOpen = true;
    }
    closeCustomer() {
        this.state.customerOpen = false;
    }
    async search(ev) {
        this.state.query = ev.target.value;
        const q = this.state.query;
        const res = await this.orm.call("laundry.order", "counter_find_partner", [q]);
        if (q === this.state.query) {
            this.state.results = res;
        }
    }
    choosePartner(p) {
        this.state.partner = p;
        this.state.newName = "";
        this.state.customerOpen = false;
    }
    useNewCustomer() {
        if (!this.state.newName.trim()) {
            return;
        }
        this.state.partner = null;
        this.state.customerOpen = false;
    }

    // ------------------------------------------------------------ save
    async save() {
        if (!this.canSave) {
            return;
        }
        this.state.saving = true;
        try {
            const res = await this.orm.call("laundry.order", "counter_create", [{
                partner_id: this.state.partner ? this.state.partner.id : false,
                new_partner: { name: this.state.newName, phone: this.state.newPhone || this.state.query },
                speed: this.state.speed,
                paid_now: this.state.paidNow,
                pay_method: this.state.payMethod,
                lines: this.state.lines.map((l) => ({ type_id: l.typeId, service_id: l.serviceId, qty: l.qty })),
            }]);
            this.state.done = res;
            this.clearAll();
            if (res.receipt) {
                await this.action.doAction(res.receipt);
            }
        } finally {
            this.state.saving = false;
        }
    }
    newOrder() {
        this.state.done = null;
    }
    openOrder() {
        const id = this.state.done.id;
        this.state.done = null;
        this.action.doAction({ type: "ir.actions.act_window", res_model: "laundry.order", res_id: id,
            views: [[false, "form"]] });
    }
}

registry.category("actions").add("sawa_laundry_counter", SawaLaundryCounter);
