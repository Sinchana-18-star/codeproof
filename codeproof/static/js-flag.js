// Loaded in <head> before the page draws: marks that scripts run, so content waiting to
// animate in starts hidden instead of flashing. Without scripts, everything just shows.
document.documentElement.classList.add("js");
