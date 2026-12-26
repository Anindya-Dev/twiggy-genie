/**
 * Maps real dish names and cuisines to matching local food assets.
 * Never fabricates unrelated imagery.
 */

const DISH_IMAGE_RULES = [
  { keywords: ["dosa", "idli", "vada", "upma", "uttapam", "pongal"], src: "/static/images/dosa.svg" },
  { keywords: ["biryani", "pulao", "rice"], src: "/static/images/biryani.svg" },
  { keywords: ["paneer", "curry", "masala", "dal", "chicken", "mutton", "korma", "butter"], src: "/static/images/curry.svg" },
  { keywords: ["noodle", "hakka", "manchurian", "fried rice", "chilli", "momos"], src: "/static/images/noodles.svg" },
  { keywords: ["gulab", "jamun", "halwa", "kheer", "cake", "ice", "brownie", "sweet", "lassi"], src: "/static/images/dessert.svg" },
  { keywords: ["chaat", "pani", "samosa", "kachori", "tikki", "bhel", "pav"], src: "/static/images/chaat.svg" },
];

export function getDishImage(dishName, cuisine = "") {
  const haystack = `${dishName || ""} ${cuisine || ""}`.toLowerCase();
  for (const rule of DISH_IMAGE_RULES) {
    if (rule.keywords.some((kw) => haystack.includes(kw))) {
      return rule.src;
    }
  }
  return "/static/images/plate.svg";
}

