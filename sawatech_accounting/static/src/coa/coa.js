/** @odoo-module **/
import { Component, onWillStart, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { formatMonetary } from "@web/views/fields/formatters";
import { _t } from "@web/core/l10n/translation";

// Chart of Accounts as a grouped list: 1 > 11 > 111 > 111001
export class SawaChartOfAccounts extends Component {
    static template = "sawatech_accounting.ChartOfAccounts";
    static props = ["*"];

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.state = useState({ search: "", showDeprecated: false, open: {}, ready: false });
        this.data = { groups: [], accounts: [] };
        onWillStart(() => this.load(true));
    }

    async load(first = false) {
        this.data = await this.orm.call("account.account", "sawa_coa_data", []);
        if (first) {
            // main groups and their sub-groups open, account families closed
            const open = {};
            for (const g of this.data.groups) {
                if (g.code.length <= 2) {
                    open[g.id] = true;
                }
            }
            this.state.open = open;
        }
        this.state.ready = true;
        if (!first) {
            this.render(true);
        }
    }

    // ----------------------------------------------------------------- tree
    get searching() {
        return this.state.search.trim().length > 0;
    }

    visible(acc) {
        if (!this.state.showDeprecated && acc.deprecated) {
            return false;
        }
        const q = this.state.search.trim().toLowerCase();
        return !q || acc.code.toLowerCase().includes(q) || acc.name.toLowerCase().includes(q);
    }

    /** Flat list of rows (groups and accounts) in display order. */
    get rows() {
        const children = {};
        const roots = [];
        for (const g of this.data.groups) {
            if (g.parent_id) {
                (children[g.parent_id] = children[g.parent_id] || []).push(g);
            } else {
                roots.push(g);
            }
        }
        const accountsOf = {};
        const orphans = [];
        for (const a of this.data.accounts) {
            if (!this.visible(a)) {
                continue;
            }
            if (a.group_id) {
                (accountsOf[a.group_id] = accountsOf[a.group_id] || []).push(a);
            } else {
                orphans.push(a);
            }
        }
        // totals and counts bottom-up
        const info = {};
        const walk = (g) => {
            let total = 0;
            let count = 0;
            for (const c of children[g.id] || []) {
                const r = walk(c);
                total += r.total;
                count += r.count;
            }
            for (const a of accountsOf[g.id] || []) {
                total += a.balance;
                count += 1;
            }
            info[g.id] = { total, count };
            return info[g.id];
        };
        roots.forEach(walk);

        const rows = [];
        const push = (g, level) => {
            const meta = info[g.id];
            if (this.searching && !meta.count) {
                return;
            }
            const open = this.searching || !!this.state.open[g.id];
            const hasChildren = (children[g.id] || []).length > 0;
            rows.push({
                kind: "group",
                key: "g" + g.id,
                group: g,
                level,
                open,
                total: meta.total,
                count: meta.count,
                canAddAccount: !hasChildren && g.code.length < 6,
                canAddGroup: g.code.length < 3,
            });
            if (!open) {
                return;
            }
            for (const c of children[g.id] || []) {
                push(c, level + 1);
            }
            for (const a of accountsOf[g.id] || []) {
                rows.push({ kind: "account", key: "a" + a.id, account: a, level: level + 1 });
            }
        };
        roots.forEach((g) => push(g, 0));
        if (orphans.length) {
            rows.push({
                kind: "group", key: "orphans", level: 0, open: true, total: orphans.reduce((s, a) => s + a.balance, 0),
                count: orphans.length, group: { id: 0, code: "", name: _t("Accounts without a group") },
                canAddAccount: false, canAddGroup: false,
            });
            for (const a of orphans) {
                rows.push({ kind: "account", key: "a" + a.id, account: a, level: 1 });
            }
        }
        return rows;
    }

    money(v) {
        try {
            return formatMonetary(v, { currencyId: this.data.currency_id });
        } catch {
            return (Math.round(v * 100) / 100).toLocaleString();
        }
    }

    // -------------------------------------------------------------- actions
    toggle(row) {
        if (this.searching || !row.group.id) {
            return;
        }
        this.state.open[row.group.id] = !this.state.open[row.group.id];
    }

    expandAll() {
        const open = {};
        for (const g of this.data.groups) {
            open[g.id] = true;
        }
        this.state.open = open;
    }

    collapseAll() {
        this.state.open = {};
    }

    openAccount(acc) {
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: "account.account",
            res_id: acc.id,
            views: [[false, "form"]],
            target: "current",
        });
    }

    async addAccount(row) {
        await this.action.doAction(
            {
                type: "ir.actions.act_window",
                res_model: "account.account",
                name: _t("New account in %s %s", row.group.code, row.group.name),
                views: [[false, "form"]],
                target: "new",
                context: { sawa_group_prefix: row.group.code },
            },
            { onClose: () => this.load() }
        );
        this.state.open[row.group.id] = true;
    }

    async addGroup(row) {
        const code = await this.orm.call("account.account", "sawa_next_group_prefix", [row.group.code]);
        await this.action.doAction(
            {
                type: "ir.actions.act_window",
                res_model: "account.group",
                name: _t("New group under %s %s", row.group.code, row.group.name),
                views: [[false, "form"]],
                target: "new",
                context: { default_code_prefix_start: code, default_code_prefix_end: code },
            },
            { onClose: () => this.load() }
        );
        this.state.open[row.group.id] = true;
    }

    editGroup(row) {
        this.action.doAction(
            {
                type: "ir.actions.act_window",
                res_model: "account.group",
                res_id: row.group.id,
                views: [[false, "form"]],
                target: "new",
            },
            { onClose: () => this.load() }
        );
    }

    openClassic() {
        this.action.doAction("account.action_account_form");
    }
}

registry.category("actions").add("sawa_chart_of_accounts", SawaChartOfAccounts);
