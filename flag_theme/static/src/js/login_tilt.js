/** @odoo-module ignore **/
// FLAG — login card tilts toward the mouse (3D effect)
(function () {
    function init() {
        const card = document.querySelector(".o_database_list");
        if (!card || window.matchMedia("(max-width: 767px)").matches) {
            return;
        }
        if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
            return;
        }
        document.addEventListener("mousemove", (ev) => {
            const x = ev.clientX / window.innerWidth - 0.5;
            const y = ev.clientY / window.innerHeight - 0.5;
            card.style.setProperty("--ry", (x * 16).toFixed(2) + "deg");
            card.style.setProperty("--rx", (-y * 12).toFixed(2) + "deg");
        });
        document.addEventListener("mouseleave", () => {
            card.style.setProperty("--ry", "-6deg");
            card.style.setProperty("--rx", "6deg");
        });
    }
    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", init);
    } else {
        init();
    }
})();
