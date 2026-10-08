/*
  Small JavaScript for Rydex. Django does the heavy work on the server,
  so the browser only needs a few helpers.
  LESSON: progressive enhancement. The site works without JS; JS makes it nicer.
*/

// 1. Mobile menu
const toggle = document.getElementById("menu-toggle");
const nav = document.getElementById("main-nav");
if (toggle && nav) {
  toggle.addEventListener("click", () => {
    const open = nav.classList.toggle("is-open");
    toggle.setAttribute("aria-expanded", String(open));
  });
}

// 2. Earnings calculator (home page and list-vehicle page)
const priceInput = document.getElementById("calc-price");
const daysInput = document.getElementById("calc-days");
if (priceInput && daysInput) {
  const money = new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 0 });
  const update = () => {
    const price = Number(priceInput.value) || 0;
    const days = Number(daysInput.value) || 0;
    document.getElementById("calc-days-out").textContent = days;
    document.getElementById("calc-total").textContent = money.format(price * days);
  };
  priceInput.addEventListener("input", update);
  daysInput.addEventListener("input", update);
  update();
}

// 3. Ask before risky actions: <form data-confirm="Are you sure?">
document.addEventListener("submit", (event) => {
  const message = event.target.dataset.confirm;
  if (message && !window.confirm(message)) event.preventDefault();
});

// 4. Fade out flash messages after a few seconds
document.querySelectorAll(".msg").forEach((el) => {
  setTimeout(() => el.classList.add("is-hidden"), 6000);
});
