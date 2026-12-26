// This script deals with page focus gain. Used to sync data on the app when multiple tabs are open
(function () {
  document.addEventListener("visibilitychange", async () => {
    if (document.visibilityState === "visible") {
      // tab became visible
      const questlineUpdatedAtEl = document.querySelector(
        "[data-questline-updated-at]",
      );

      if (questlineUpdatedAtEl === null) return; // page has no <div>: do nothing

      const currentUpdatedAt = Number(
        // this tab's own copy
        questlineUpdatedAtEl.dataset.questlineUpdatedAt,
      );
      const getQuestlineUpdatedAtUrl =
        questlineUpdatedAtEl.dataset.questlineUpdatedAtUrl;

      const response = await fetch(getQuestlineUpdatedAtUrl); // ask the database
      if (!response.ok) return;
      const data = await response.json();
      const newestQuestlineUpdatedAt = data.updated_at; // the database's time

      if (newestQuestlineUpdatedAt > currentUpdatedAt) {
        // database newer?
        window.location.reload(); // → reload
      }
    }
  });
})();
