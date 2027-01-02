// Independent baseline on the typed valid domain only. Not an earlier production build.
export const countShown = (scores, minimum) => scores.reduce((n,s)=>n+(s>=minimum),0);
