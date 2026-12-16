/** @odoo-module **/
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { loadCSS, loadJS } from "@web/core/assets";
import { _t } from "@web/core/l10n/translation";
import { Component, onMounted, onWillStart, onWillUnmount, useRef, useState } from "@odoo/owl";

const LIB = "/sawatech_car_rental/static/lib/leaflet/";
const REGION = "/sawatech_car_rental/static/src/data/region.json";
// shown only while the online map tiles cannot be reached
const CITIES = [
    ["Muscat", "مسقط", 23.588, 58.383], ["Seeb", "السيب", 23.67, 58.19], ["Sohar", "صحار", 24.347, 56.709],
    ["Barka", "بركاء", 23.68, 57.89], ["Rustaq", "الرستاق", 23.39, 57.42], ["Nizwa", "نزوى", 22.933, 57.533],
    ["Ibri", "عبري", 23.226, 56.515], ["Sur", "صور", 22.567, 59.529], ["Ibra", "إبراء", 22.69, 58.53],
    ["Buraimi", "البريمي", 24.25, 55.79], ["Duqm", "الدقم", 19.66, 57.7], ["Salalah", "صلالة", 17.02, 54.09],
    ["Khasab", "خصب", 26.18, 56.25], ["Dubai", "دبي", 25.2, 55.27], ["Abu Dhabi", "أبوظبي", 24.45, 54.38],
];

function esc(value) {
    return String(value ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
}

function pinHtml(color, outside, selected) {
    return `<div class="o_sawa_pin ${outside ? "o_sawa_pin_out" : ""} ${selected ? "o_sawa_pin_sel" : ""}">
        <svg viewBox="0 0 32 42" width="32" height="42"><path d="M16 1C7.7 1 1 7.6 1 15.8 1 27 16 41 16 41s15-14 15-25.2C31 7.6 24.3 1 16 1z"
        fill="${color}" stroke="#1b2733" stroke-width="1.6"/><circle cx="16" cy="15.5" r="8.2" fill="#fff"/></svg>
        <i class="fa fa-car" style="color:${color}"></i></div>`;
}

export class SawaFleetMap extends Component {
    static template = "sawatech_car_rental.FleetMap";
    static props = ["*"];

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.mapRef = useRef("map");
        this.state = useState({ data: null, filter: "all", search: "", selectedId: null, online: false });
        onWillStart(async () => {
            await Promise.all([
                loadCSS(LIB + "leaflet.css"), loadCSS(LIB + "MarkerCluster.css"), loadCSS(LIB + "MarkerCluster.Default.css"),
            ]);
            await loadJS(LIB + "leaflet.js");
            await loadJS(LIB + "leaflet.markercluster.js");
            const [data, region] = await Promise.all([
                this.orm.call("fleet.vehicle", "get_fleet_map_data", []),
                fetch(REGION).then((r) => r.json()).catch(() => null),
            ]);
            this.state.data = data;
            this.region = region;
        });
        onMounted(() => this.initMap());
        onWillUnmount(() => {
            clearInterval(this.timer);
            this.map?.remove();
        });
    }

    // ------------------------------------------------------------------ map
    initMap() {
        const L = window.L;
        const map = (this.map = L.map(this.mapRef.el, { zoomControl: true, attributionControl: true, preferCanvas: false }));
        map.setView([22.6, 57.4], 7);
        if (this.region) {
            L.geoJSON(this.region, {
                interactive: false,
                style: (f) => ({
                    color: f.properties.home ? "#8d7b6a" : "#b9ada0", weight: f.properties.home ? 1.6 : 1,
                    fillColor: f.properties.home ? "#f4efe6" : "#ece6db", fillOpacity: 1,
                }),
            }).addTo(map);
        }
        this.cityLayer = L.layerGroup(CITIES.map(([en, ar, lat, lng]) => L.marker([lat, lng], {
            interactive: false,
            icon: L.divIcon({ className: "o_sawa_city", html: `<span class="o_sawa_city_dot"></span><b>${ar}</b>`, iconSize: [0, 0] }),
        }))).addTo(map);
        const tiles = L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
            maxZoom: 19, attribution: '&copy; <a href="https://www.openstreetmap.org/copyright" target="_blank">OpenStreetMap</a>',
        });
        tiles.once("tileload", () => {
            this.state.online = true;
            map.removeLayer(this.cityLayer);
        });
        tiles.addTo(map);
        const z = this.state.data.zone;
        if (z.radius_km > 0) {
            this.zoneLayer = L.circle([z.lat, z.lng], {
                radius: z.radius_km * 1000, color: "#1f6fd1", weight: 2, dashArray: "8 8", fillColor: "#1f6fd1", fillOpacity: 0.06,
                interactive: false,
            }).addTo(map);
            L.marker([z.lat + z.radius_km / 111.0, z.lng], {
                interactive: false,
                icon: L.divIcon({ className: "o_sawa_zone_label", html: `<span>${esc(z.name)} · ${z.radius_km} km</span>`, iconSize: [0, 0] }),
            }).addTo(map);
        }
        this.cluster = L.markerClusterGroup({
            showCoverageOnHover: false, maxClusterRadius: 45, spiderfyOnMaxZoom: true,
            iconCreateFunction: (c) => L.divIcon({
                className: "", iconSize: [32, 42], iconAnchor: [16, 41],
                html: `${pinHtml("#2f6f8f", c.getAllChildMarkers().some((m) => m.options.outside), false)}
                       <span class="o_sawa_pin_count">${c.getChildCount()}</span>`,
            }),
        }).addTo(map);
        this.trailLayer = L.layerGroup().addTo(map);
        map.on("popupopen", (ev) => this.bindPopup(ev.popup.getElement()));
        this.renderMarkers(true);
        const wanted = this.props.action?.params?.vehicle_id;
        if (wanted) {
            this.select(wanted);
        }
        this.timer = setInterval(() => this.reload(), 60000);
        setTimeout(() => map.invalidateSize(), 200);
    }

    async reload() {
        this.state.data = await this.orm.call("fleet.vehicle", "get_fleet_map_data", []);
        this.renderMarkers(false);
    }

    get visible() {
        const data = this.state.data;
        if (!data) {
            return [];
        }
        const q = this.state.search.trim().toLowerCase();
        return data.vehicles.filter((v) => {
            if (this.state.filter === "outside" ? !v.outside : this.state.filter !== "all" && v.state !== this.state.filter) {
                return false;
            }
            return !q || `${v.plate} ${v.name} ${v.customer} ${v.place} ${v.contract}`.toLowerCase().includes(q);
        });
    }

    countFor(key) {
        const rows = this.state.data?.vehicles || [];
        if (key === "all") {
            return rows.length;
        }
        if (key === "outside") {
            return rows.filter((v) => v.outside).length;
        }
        return rows.filter((v) => v.state === key).length;
    }

    renderMarkers(fit) {
        const L = window.L;
        this.cluster.clearLayers();
        this.markers = {};
        const rows = this.visible.filter((v) => v.located);
        for (const v of rows) {
            const m = L.marker([v.lat, v.lng], {
                outside: v.outside, title: v.plate,
                icon: L.divIcon({ className: "", html: pinHtml(v.outside ? "#d93025" : v.color, v.outside, v.id === this.state.selectedId),
                    iconSize: [32, 42], iconAnchor: [16, 41], popupAnchor: [0, -38] }),
            });
            m.bindPopup(this.popupHtml(v), { minWidth: 250 });
            m.on("click", () => this.select(v.id, false));
            this.cluster.addLayer(m);
            this.markers[v.id] = m;
        }
        if (fit) {
            const pts = rows.map((v) => [v.lat, v.lng]);
            if (this.zoneLayer) {
                const b = this.zoneLayer.getBounds();
                pts.push([b.getNorth(), b.getEast()], [b.getSouth(), b.getWest()]);
            }
            if (pts.length) {
                this.map.fitBounds(pts, { padding: [30, 30], maxZoom: 12 });
            }
        }
        this.drawTrail();
    }

    popupHtml(v) {
        const when = v.at ? new Date(v.at.replace(" ", "T") + "Z").toLocaleString() : "";
        return `<div class="o_sawa_pop">
            <div class="o_sawa_pop_head"><span class="o_sawa_plate">${esc(v.plate)}</span> ${esc(v.name)}</div>
            <div><span class="o_sawa_dot" style="background:${v.color}"></span>${esc(v.state_label)}
                ${v.outside ? `<span class="badge text-bg-danger ms-1">${esc(_t("Outside zone"))} · ${v.distance} km</span>` : ""}</div>
            ${v.customer ? `<div><i class="fa fa-user me-1"></i>${esc(v.customer)} · ${esc(v.contract)}</div>` : ""}
            ${v.place ? `<div><i class="fa fa-map-marker me-1"></i>${esc(v.place)}</div>` : ""}
            <div class="text-muted small">${esc(when)}${v.speed ? ` · ${v.speed} km/h` : ""} · ${Math.round(v.odometer).toLocaleString()} km</div>
            <div class="o_sawa_pop_btns">
                <button class="btn btn-sm btn-primary" data-act="vehicle" data-id="${v.id}">${esc(_t("Vehicle"))}</button>
                ${v.contract_id ? `<button class="btn btn-sm btn-secondary" data-act="contract" data-id="${v.contract_id}">${esc(_t("Contract"))}</button>` : ""}
                <button class="btn btn-sm btn-link" data-act="gmaps" data-lat="${v.lat}" data-lng="${v.lng}">Google Maps</button>
            </div></div>`;
    }

    bindPopup(el) {
        el.querySelectorAll("[data-act]").forEach((btn) => {
            btn.onclick = () => {
                const act = btn.dataset.act;
                if (act === "gmaps") {
                    this.openGoogle(btn.dataset.lat, btn.dataset.lng);
                } else {
                    this.openRecord(act === "contract" ? "sawa.rental.contract" : "fleet.vehicle", parseInt(btn.dataset.id));
                }
            };
        });
    }

    drawTrail() {
        const L = window.L;
        this.trailLayer.clearLayers();
        const v = this.state.data.vehicles.find((x) => x.id === this.state.selectedId);
        if (!v || v.trail.length < 2) {
            return;
        }
        L.polyline(v.trail, { color: v.color, weight: 4, opacity: 0.75, dashArray: "2 8", lineCap: "round" }).addTo(this.trailLayer);
        for (const p of v.trail.slice(0, -1)) {
            L.circleMarker(p, { radius: 3, color: v.color, fillColor: "#fff", fillOpacity: 1, weight: 2 }).addTo(this.trailLayer);
        }
    }

    // --------------------------------------------------------------- actions
    select(id, fly = true) {
        this.state.selectedId = id;
        const v = this.state.data.vehicles.find((x) => x.id === id);
        this.renderMarkers(false);
        if (!v || !v.located) {
            return;
        }
        const m = this.markers[id];
        if (fly && m) {
            this.cluster.zoomToShowLayer(m, () => m.openPopup());
            if (v.trail.length > 1) {
                this.map.flyToBounds(window.L.latLngBounds(v.trail).pad(0.3), { maxZoom: 12, duration: 0.8 });
            }
        }
    }

    setFilter(key) {
        this.state.filter = key;
        this.renderMarkers(true);
    }

    onSearch(ev) {
        this.state.search = ev.target.value;
        this.renderMarkers(false);
    }

    openGoogle(lat, lng) {
        if (lat === undefined) {
            const v = this.state.data.vehicles.find((x) => x.id === this.state.selectedId);
            if (v?.located) {
                [lat, lng] = [v.lat, v.lng];
            } else {
                const c = this.map.getCenter();
                [lat, lng] = [c.lat, c.lng];
            }
        }
        window.open(`https://www.google.com/maps/search/?api=1&query=${lat},${lng}`, "_blank");
    }

    openRecord(model, id) {
        this.action.doAction({ type: "ir.actions.act_window", res_model: model, res_id: id, views: [[false, "form"]], target: "current" });
    }

    shortTime(at) {
        if (!at) {
            return "";
        }
        const d = new Date(at.replace(" ", "T") + "Z");
        const mins = Math.round((Date.now() - d.getTime()) / 60000);
        if (mins < 60) {
            return _t("%s min ago", Math.max(mins, 0));
        }
        if (mins < 1440) {
            return _t("%s h ago", Math.round(mins / 60));
        }
        return d.toLocaleDateString();
    }
}

registry.category("actions").add("sawa_rental_fleet_map", SawaFleetMap);
