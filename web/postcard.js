export const byId = id => document.getElementById(id);

export function writeNote(place, words, location, caption) {
  place.textContent = location.trim();
  place.hidden = !place.textContent;
  words.textContent = caption.trim();
  words.hidden = !words.textContent;
  place.parentElement.hidden = place.hidden && words.hidden;
  place.parentElement.classList.toggle("is-long", words.textContent.length > 64 || words.textContent.includes("\n"));
}

export function fitPhoto(scene, width, height) {
  if (width > 0 && height > 0) {
    scene.style.setProperty("--photo-ratio", String(width / height));
    scene.classList.toggle("portrait", width < height);
  }
}