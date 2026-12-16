document.querySelectorAll("button[data-dialog]").forEach((button) => {
  button.addEventListener("click", () =>
    document.getElementById(button.dataset.dialog).showModal(),
  );
});
document.querySelectorAll("dialog .close").forEach((button) => {
  button.addEventListener("click", () => button.closest("dialog").close());
});
document.querySelector(".history")?.addEventListener("change", (event) => {
  location.href = "/reviews/" + event.target.value;
});
const search = document.querySelector("#search form");
search.addEventListener("submit", () => {
  const button = search.querySelector(".primary");
  button.textContent = "Searching selected sources…";
  button.disabled = true;
});
