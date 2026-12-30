// What a message may carry, as the API enforces it (routers/chat.py): the server
// decides from the bytes, and this only saves a round trip for the obvious cases.

export const MAX_FILES = 10;
export const MAX_BYTES = 10 * 1024 * 1024;
/** For the picker. iOS reports no type for some HEIC photos, so extensions are listed too. */
export const ACCEPT =
  "application/pdf,image/png,image/jpeg,image/heic,image/heif,image/webp,.heic,.heif";

const TYPE = /^(application\/pdf|image\/(png|jpeg|heic|heif|webp))$/;
const EXTENSION = /\.(pdf|png|jpe?g|heic|heif|webp)$/i;

const same = (a: File, b: File) =>
  a.name === b.name && a.size === b.size && a.lastModified === b.lastModified;

/**
 * Adds picked, dropped or pasted files to those already attached. A file that
 * cannot be sent is left out, and `problem` says which and why.
 */
export function attach(current: File[], incoming: File[]): { files: File[]; problem: string } {
  const files = [...current];
  const problems: string[] = [];
  let over = 0;
  for (const file of incoming) {
    if (files.some((f) => same(f, file))) continue;
    if (!TYPE.test(file.type) && !EXTENSION.test(file.name))
      problems.push(`${file.name} is not a PDF, screenshot or photo.`);
    else if (file.size === 0) problems.push(`${file.name} is empty.`);
    else if (file.size > MAX_BYTES) problems.push(`${file.name} is over 10 MB.`);
    else if (files.length >= MAX_FILES) over += 1;
    else files.push(file);
  }
  if (over > 0)
    problems.push(
      `A message takes up to ${MAX_FILES} files, so ${over === 1 ? "1 was" : `${over} were`} left out. Send the rest next.`,
    );
  return { files, problem: problems.join(" ") };
}
