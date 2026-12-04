const canvas = document.querySelector(".map-canvas"); // the coordinate space
const edges = document.querySelector("[data-edges]");
const mapErrors = JSON.parse(
  document.getElementById("map-errors")?.textContent ?? "[]",
);

const SVG_NS = "http://www.w3.org/2000/svg";

// How far the curve pulls straight out of each edge before bending.
const EDGE_CURVE = 60;
// Breathing room a card keeps from the border, all four sides. Must be >= the 10px
// .qcard-actions overhang in map-edit.css, or its buttons cross the edge.
const CARD_GUTTER = 10;
// px of travel before a press counts as a drag, not a click
const DRAG_THRESHOLD = 4;
const MIN_CANVAS_HEIGHT = 680;
const GROW_THRESHOLD = 20;
const GROW_AMOUNT = 20;
const BOTTOM_PADDING = 20;
const HEIGHT_SETTLE_DURATION = 180;
let heightSettleTimer = null;

function stopHeightTransition() {
  if (heightSettleTimer !== null) {
    window.clearTimeout(heightSettleTimer);
    heightSettleTimer = null;
  }

  canvas.style.removeProperty("transition");
}

function contentHeight() {
  let lowestQuestBottom = 0;

  document.querySelectorAll(".qgroup").forEach((group) => {
    lowestQuestBottom = Math.max(
      lowestQuestBottom,
      group.offsetTop + group.offsetHeight,
    );
  });

  return Math.max(MIN_CANVAS_HEIGHT, lowestQuestBottom + BOTTOM_PADDING);
}

function fitCanvasToQuests({ animate = false } = {}) {
  const targetHeight = contentHeight();

  if (!animate || targetHeight === canvas.clientHeight) {
    stopHeightTransition();
    canvas.style.height = `${targetHeight}px`;
    return;
  }

  stopHeightTransition();
  canvas.style.transition = `height ${HEIGHT_SETTLE_DURATION}ms ease`;
  canvas.style.height = `${targetHeight}px`;

  heightSettleTimer = window.setTimeout(() => {
    canvas.style.removeProperty("transition");
    heightSettleTimer = null;
  }, HEIGHT_SETTLE_DURATION);
}

function growCanvasForQuest(top, questHeight) {
  const requiredHeight = top + questHeight + GROW_THRESHOLD;
  if (requiredHeight < canvas.clientHeight) return;

  stopHeightTransition();
  const missingHeight = requiredHeight - canvas.clientHeight;
  const growthSteps = Math.max(1, Math.ceil(missingHeight / GROW_AMOUNT));
  canvas.style.height = `${canvas.clientHeight + growthSteps * GROW_AMOUNT}px`;
}

const previewDialog = document.getElementById("quest-preview");
let previewedGroup = null;

function setTextWithLineBreaks(element, value) {
  element.replaceChildren();

  value.split(/\r?\n/).forEach((line, index) => {
    if (index > 0) element.appendChild(document.createElement("br"));
    element.appendChild(document.createTextNode(line));
  });
}

function populatePreview(group) {
  const preview = JSON.parse(group.dataset.preview);
  const isOptional = preview.is_optional;

  previewDialog.querySelector("[data-preview-crumb]").textContent = isOptional
    ? "SIDE QUEST"
    : `QUEST ${group.dataset.questIndex} OF ${group.dataset.questTotal}`;
  previewDialog.querySelector("[data-preview-optional]").hidden = !isOptional;
  previewDialog.querySelector("[data-preview-title]").textContent =
    preview.title;

  const body = previewDialog.querySelector("[data-preview-body]");
  body.hidden = !preview.description;
  setTextWithLineBreaks(body, preview.description);

  const prerequisiteLine = previewDialog.querySelector(
    "[data-preview-prerequisite-line]",
  );
  const prerequisites = previewDialog.querySelector(
    "[data-preview-prerequisites]",
  );
  prerequisites.replaceChildren();
  prerequisiteLine.hidden = preview.prerequisites.length === 0;

  preview.prerequisites.forEach((title, index) => {
    const prerequisite = document.createElement("strong");
    prerequisite.textContent = title;
    prerequisites.appendChild(prerequisite);
    if (index < preview.prerequisites.length - 1) {
      prerequisites.appendChild(document.createTextNode(", "));
    }
  });

  const objectiveCount = preview.objectives.length;
  previewDialog.querySelector("[data-preview-objective-count]").textContent =
    `${objectiveCount} TRIAL${objectiveCount === 1 ? "" : "S"}`;

  const objectiveList = previewDialog.querySelector(
    "[data-preview-objectives]",
  );
  const emptyState = previewDialog.querySelector("[data-preview-empty]");
  objectiveList.replaceChildren();
  objectiveList.hidden = objectiveCount === 0;
  emptyState.hidden = objectiveCount !== 0;

  preview.objectives.forEach((objective) => {
    const template = previewDialog.querySelector(
      `[data-preview-objective-template="${objective.type}"]`,
    );
    if (!template) return;

    const row = template.content.cloneNode(true);
    row.querySelector("[data-preview-objective-title]").textContent =
      objective.title;

    const detail = row.querySelector("[data-preview-objective-detail]");
    detail.hidden = !objective.description;
    if (objective.description) {
      setTextWithLineBreaks(
        row.querySelector("[data-preview-objective-description]"),
        objective.description,
      );
    }

    if (objective.type === "sliderobjective") {
      row.querySelector("[data-preview-objective-range]").textContent =
        `${objective.min_value} – ${objective.goal_value}`;
      row.querySelector("[data-preview-objective-goal]").textContent =
        objective.goal_value;

      const slider = row.querySelector("[data-preview-slider]");
      slider.min = objective.min_value;
      slider.max = objective.goal_value;
      slider.value = objective.min_value;
    }

    objectiveList.appendChild(row);
  });
}

function viewQuest(group) {
  populatePreview(group);
  group.classList.add("is-previewing");
  previewedGroup = group;
  previewDialog.showModal();
}

// The point on `box`'s edge that faces `other`, plus which way that edge faces.
function anchor(box, other) {
  const cx = box.offsetLeft + box.offsetWidth / 2; // this card's centre
  const cy = box.offsetTop + box.offsetHeight / 2;
  const ox = other.offsetLeft + other.offsetWidth / 2; // the other card's centre
  const oy = other.offsetTop + other.offsetHeight / 2;

  const dx = ox - cx; // how far right the other card is (negative = left)
  const dy = oy - cy; // how far down  the other card is (negative = up)

  if (Math.abs(dx) > Math.abs(dy)) {
    // mostly side by side → leave from the left or right edge, at mid-height
    return {
      x: dx > 0 ? box.offsetLeft + box.offsetWidth : box.offsetLeft,
      y: cy,
      dx: dx > 0 ? 1 : -1, // facing right or left
      dy: 0,
    };
  }

  // mostly stacked → leave from the top or bottom edge, at mid-width
  return {
    x: cx,
    y: dy > 0 ? box.offsetTop + box.offsetHeight : box.offsetTop,
    dx: 0,
    dy: dy > 0 ? 1 : -1, // facing down or up
  };
}

function drawEdges() {
  edges.replaceChildren();

  document.querySelectorAll(".qgroup").forEach((group) => {
    const ids = group.dataset.prerequisites.split(",").filter(Boolean);

    ids.forEach((id) => {
      const from = document.querySelector(`[data-quest-id="${id}"]`);
      if (!from) return;

      const a = anchor(from, group); // on the prerequisite, facing this quest
      const b = anchor(group, from); // on this quest, facing the prerequisite

      // Control points sit straight out from each edge, so the curve leaves and
      // arrives perpendicular to the card instead of just bending. They are
      // magnets — the line never touches them.
      const c1x = a.x + a.dx * EDGE_CURVE;
      const c1y = a.y + a.dy * EDGE_CURVE;
      const c2x = b.x + b.dx * EDGE_CURVE;
      const c2y = b.y + b.dy * EDGE_CURVE;

      // <path>, not <line>: a line has two points, a cubic bézier needs four.
      // d = "M start C control1, control2, end"
      const path = document.createElementNS(SVG_NS, "path");
      path.setAttribute("class", "map-edge");
      path.setAttribute(
        "d",
        `M ${a.x} ${a.y} C ${c1x} ${c1y}, ${c2x} ${c2y}, ${b.x} ${b.y}`,
      );
      edges.appendChild(path);
    });
  });
}

function renderErrors() {
  if (mapErrors.length === 0) return;

  const errorTemplate = document.querySelector("[data-map-error-template]");
  const errorList = document.querySelector("[data-map-errors-list]");

  mapErrors.forEach((mapError) => {
    const errorTypeTransform = mapError.error_type.replaceAll("_", " ");

    mapError.quest_ids.forEach((questId) => {
      const questGroup = document.querySelector(`[data-quest-id="${questId}"]`);
      questGroup.classList.add("is-invalid");

      // 1. Get the tooltip container
      const tooltipContainer = questGroup.querySelector("[data-quest-errors]");
      // 2. Clone the template
      const errorRow = errorTemplate.content.cloneNode(true);
      // 3. Fill the copy
      errorRow.querySelector("[data-error-tag]").textContent =
        errorTypeTransform;
      errorRow.querySelector("[data-error-message]").textContent =
        mapError.message;
      // 4. Append to the tooltip container
      tooltipContainer.append(errorRow);
    });

    const errorListClone = errorTemplate.content.cloneNode(true);
    errorListClone.querySelector("[data-error-tag]").textContent =
      errorTypeTransform;
    errorListClone.querySelector("[data-error-message]").textContent =
      mapError.message;
    errorList.append(errorListClone);
  });

  const errorButton = document.querySelector("[data-map-errors-button]");
  errorButton.classList.add("has-errors");
  errorButton.disabled = false;
  document.querySelector("[data-map-errors-label]").textContent =
    `${mapErrors.length} PROBLEM${mapErrors.length === 1 ? "" : "S"}`;
}

// ---- MOVE ----

// A drag is four events stitched together, so the grab has to be remembered
// between them — hence module scope rather than consts inside the handler.
// draggedGroup also answers "is a drag happening?", since pointermove fires on
// plain hover too.
let draggedGroup = null;
let grabX = 0;
let grabY = 0;
let dragged = false;
let pressX = 0;
let pressY = 0;

document.querySelectorAll(".qgroup[data-move-url]").forEach((group) => {
  group.addEventListener("pointerdown", (event) => {
    if (event.target.closest("button")) return;
    event.preventDefault(); // .qcard is an <a> — stops the native drag ghost
    stopHeightTransition();

    dragged = false;
    pressX = event.clientX;
    pressY = event.clientY;

    const rectangle = group.getBoundingClientRect(); // viewport coords, like clientX/Y

    draggedGroup = group;
    group.classList.add("is-dragging"); // drives the grabbing cursor + z-index
    grabX = event.clientX - rectangle.left; // how far into the card we grabbed
    grabY = event.clientY - rectangle.top;

    // Keeps this pointer's events coming here even once the cursor leaves.
    group.setPointerCapture(event.pointerId);
  });

  group.addEventListener("pointermove", (event) => {
    if (draggedGroup === null) return; // hover, not a drag

    if (!dragged) {
      const dx = event.clientX - pressX;
      const dy = event.clientY - pressY;

      if (Math.hypot(dx, dy) > DRAG_THRESHOLD) {
        dragged = true;
      }
    }

    // pointer − canvas position − grab = the card's left/top inside the canvas.
    // Rect is read live, so a scrolled canvas needs no correction.
    const canvasRect = canvas.getBoundingClientRect();
    const left = event.clientX - canvasRect.left - grabX;
    const top = event.clientY - canvasRect.top - grabY;

    if (dragged) {
      growCanvasForQuest(top, group.offsetHeight);
    }

    // The furthest a card's edge can sit and still keep its buttons inside.
    const maxHorizontalPosition =
      canvas.clientWidth - group.offsetWidth - CARD_GUTTER;
    // Clamp: lift to the gutter, then cap at the far edge. Both bounds usually
    // lose — they only win once the card has been dragged past them.
    const clampedHorizontalPosition = Math.min(
      Math.max(left, CARD_GUTTER),
      maxHorizontalPosition,
    );

    const maxVerticalPosition =
      canvas.clientHeight - group.offsetHeight - CARD_GUTTER;
    const clampedVerticalPosition = Math.min(
      Math.max(top, CARD_GUTTER),
      maxVerticalPosition,
    );

    draggedGroup.style.left = `${clampedHorizontalPosition}px`;
    draggedGroup.style.top = `${clampedVerticalPosition}px`;

    drawEdges();
  });

  // The drag is only visual until here — the DB still holds the old coords.
  group.addEventListener("pointerup", async (element) => {
    if (!draggedGroup) return;

    const wasDrag = dragged; // read before anything resets
    const moved = draggedGroup; // keep the reference; await outlives the flag
    draggedGroup = null;
    moved.classList.remove("is-dragging");

    if (!wasDrag) {
      viewQuest(moved);
      return;
    }

    fitCanvasToQuests({ animate: true });

    // When cursor releases, make a form with the x and y coordinates of the dragged card to send to the BE so they can be stored in the database, surviving reloads and app restarts
    const body = new FormData(); // no form to read, so build one
    body.append("coord_x", parseFloat(moved.style.left)); // "360px" → 360
    body.append("coord_y", parseFloat(moved.style.top));

    const csrfToken = document.querySelector(
      "[name=csrfmiddlewaretoken]",
    ).value;

    const response = await fetch(moved.dataset.moveUrl, {
      method: "POST",
      headers: { "X-CSRFToken": csrfToken }, // hand-built body has no token in it
      body,
    });

    // Nothing to do on success — the card is already there. On failure the page
    // is lying about what's stored, so reload to the truth.
    if (!response.ok) {
      window.location.reload();
    }
  });

  // The browser can revoke a pointer mid-drag (OS gesture, interrupted touch) —
  // then pointerup never fires and draggedGroup would stay set, so the next plain
  // hover would drag the card with no button held. No POST: the card never landed
  // anywhere deliberate, so it keeps its old coords and snaps back on next load.
  group.addEventListener("pointercancel", () => {
    if (!draggedGroup) return;

    draggedGroup.classList.remove("is-dragging");
    draggedGroup = null;
    fitCanvasToQuests({ animate: true });
  });
});

document.querySelectorAll(".qgroup:not([data-move-url])").forEach((group) => {
  group.addEventListener("click", (e) => {
    e.preventDefault();
    viewQuest(group);
  });
});

// ✕ button — <a href="#">, so stop the fragment nav, then close.
previewDialog.querySelector(".preview-close").addEventListener("click", (e) => {
  e.preventDefault();
  previewDialog.close();
});

// Backdrop click: showModal() reports a ::backdrop hit as target === the dialog
// itself; a click on .preview-panel targets a child, so this only fires outside.
previewDialog.addEventListener("click", (e) => {
  if (e.target === previewDialog) previewDialog.close();
});

previewDialog.addEventListener("close", () => {
  previewedGroup?.classList.remove("is-previewing");
  previewedGroup = null;
});

fitCanvasToQuests();
drawEdges();
renderErrors();
