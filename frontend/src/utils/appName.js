/**
 * App names: unique across DevFlow, because they name the project's Jenkins
 * job, its image tag and (once deploys exist) its hostname. Same rules as the
 * backend (app/schemas/project.py): a DNS label.
 */

export const APP_NAME_MAX_LENGTH = 63;
const APP_NAME_PATTERN = /^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$/;

export const APP_NAME_RULES = "Lowercase letters, digits and '-' (not at the start or end), up to 63 characters.";

/** A valid app name made from any text, e.g. a repo name: "My_Shop.v2" -> "my-shop-v2". */
export function toAppName(text) {
  const name = text
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '')
    .slice(0, APP_NAME_MAX_LENGTH)
    .replace(/-+$/, '');
  return name || 'app';
}

export const isValidAppName = (name) => APP_NAME_PATTERN.test(name);
