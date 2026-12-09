const draftBtns = document.querySelectorAll("[data-questline-draft-btn]");
const draftDialog = document.querySelector("[data-questline-draft-dialog]");
const dialogTitle = document.querySelector("[data-questline-draft-title]");
const copyQuestlineForm = document.querySelector("[data-questline-copy-form]");
const resetQuestlineForm = document.querySelector(
  "[data-questline-reset-form]",
);

draftBtns.forEach((btn) =>
  btn.addEventListener("click", (e) => moveToDraft(e, btn)),
);

function moveToDraft(e, btn) {
  const questlineIsStarted = "questlineProgress" in btn.dataset; // Check if progress exists, since we add it in the template dataset only if it does

  if (!questlineIsStarted) return;

  e.preventDefault();
  const questlineTitle = btn.dataset.questlineTitle;
  const questlineDuplicateUrl = btn.dataset.questlineDuplicateUrl;
  const questlineStatusUrl = btn.dataset.questlineStatusUrl;

  dialogTitle.textContent = questlineTitle;
  copyQuestlineForm.action = questlineDuplicateUrl;
  resetQuestlineForm.action = questlineStatusUrl;

  draftDialog.showModal();
}
