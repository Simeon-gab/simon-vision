const SHORT = new Intl.DateTimeFormat("en", { day: "numeric", month: "short" });
const FULL = new Intl.DateTimeFormat("en", { weekday: "short", day: "numeric", month: "short" });

export const shortDay = (iso: string) => SHORT.format(new Date(`${iso}T00:00:00`));
export const fullDay = (iso: string) => FULL.format(new Date(`${iso}T00:00:00`));
