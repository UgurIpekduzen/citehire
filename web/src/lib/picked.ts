// The CV files the API reads: a PDF, a PNG or a JPEG.
const SUPPORTED = /\.(pdf|png|jpe?g)$/i

// What is sent on: the files of a drop, a choice or a folder that the API
// reads, and how many of the others were left out.
export type Picked = { files: File[]; skipped: number }

export function pick(list: FileList | File[] | null): Picked {
  const all = list === null ? [] : Array.from(list)
  // A dropped folder arrives as an entry of no size and no type; a folder
  // chosen with the folder button brings every file of it, whatever its type.
  const files = all.filter((file) => SUPPORTED.test(file.name))
  return { files, skipped: all.length - files.length }
}
