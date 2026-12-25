/* ============================================================================
   50c · WRITING SECTIONS OF THE CONFIG
   Puts values in a section where Klipper reads it, so it does not refuse to
   start over a clash: its own block at the end of printer.cfg when the section
   is there (SAVE_CONFIG wrote it); else the section of printer.cfg; else the
   included file that has it; else a new section in printer.cfg, before
   Klipper's block. The input shaper (1.89) and, from 1.204.0, TMC Autotune.
   ========================================================================== */

const CONFIG_MAIN_FILE = "printer.cfg";
const CONFIG_AUTOSAVE_MARK = /^#\*#\s*<-+\s*SAVE_CONFIG\s*-+>/;

/**
 * Writes `section` in the [name] found between lines `from` and `to` (Klipper's own block, the lines after SAVE_CONFIG's
 * mark, when `autosave`): a setting already there gets its new value, the others of `values` are added at the end of the
 * section; those of `ifThere` only replace a line that is there. What was written, or null without the section.
 */
function writeSection(lines, from, to, section, autosave) {
  const read = (line) => (autosave ? line.replace(/^#\*#\s?/, "") : line);
  const name = section.name.split(/\s+/).map((word) => word.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join("\\s+");
  const header = new RegExp("^\\s*\\[\\s*" + name + "\\s*\\]\\s*([#;].*)?\\s*$", "i"); // the last \s*: a CRLF file
  let start = -1;
  for (let index = from; index < to; index += 1)
    if (header.test(read(lines[index]))) {
      start = index;
      break;
    }
  if (start < 0) return null;
  let end = start + 1;
  while (end < to && !isSectionHeader(read(lines[end]))) end += 1;
  let last = end - 1;
  while (last > start && /^\s*([#;]|$)/.test(read(lines[last]))) last -= 1; // the comments below belong to what follows
  const left = { ...section.values };
  const written = {};
  const line = (key, value) => (autosave ? "#*# " + key + " = " : key + ": ") + value;
  let above = null; // the indentation of the option above: a deeper line continues its value, as Klipper reads it
  for (let index = start + 1; index <= last; index += 1) {
    const text = read(lines[index]);
    if (/^\s*([#;]|$)/.test(text)) continue;
    const indent = /^\s*/.exec(text)[0];
    if (above !== null && indent.length > above) continue;
    above = indent.length;
    const key = configLineKey(text.slice(indent.length));
    const from = [left, section.ifThere || {}].find((values) => key && Object.prototype.hasOwnProperty.call(values, key));
    if (!from) continue;
    written[key] = from[key];
    // the comment stays, as Klipper reads one (and a CRLF file's \r); Klipper's own block has none
    const tail = autosave ? "" : (/(\s*#|\s+;)[\s\S]*$|\r$/.exec(lines[index]) || [""])[0];
    lines[index] = (autosave ? "" : indent) + line(key, from[key]) + tail; // without it the next indented line would continue it
    delete left[key];
  }
  lines.splice(last + 1, 0, ...Object.keys(left).map((key) => line(key, left[key])));
  return { ...written, ...left };
}

/** A config file as it is now (not the copy the dashboard keeps: Klipper or someone else may have changed it). */
async function readConfigFresh(path) {
  configFileCache.delete(path);
  return configFilesApi.read(path);
}

/** The files an [include …] line names (a * or ? in the name: the matching files of that folder, in order). */
async function includedConfigFiles(folder, pattern) {
  const path = joinPath(folder, pattern.replace(/^\.\//, ""));
  const name = path.split("/").pop();
  if (!/[*?[]/.test(name)) return [path];
  const match = new RegExp("^" + name.replace(/[.+^${}()|\\]/g, "\\$&").replace(/\*/g, ".*").replace(/\?/g, ".") + "$");
  try {
    const { files } = await configFilesApi.listDirectory(parentPath(path));
    return files
      .map((file) => file.path)
      .filter((one) => match.test(one.split("/").pop()))
      .sort();
  } catch (error) {
    return [];
  }
}

/** The first file these lines include (or include in turn) with the section, the section written in its lines. */
async function writeIncludedSection(lines, folder, section, open, seen, depth) {
  if (depth > 5) return null;
  for (const one of lines) {
    const match = /^\s*\[\s*include\s+([^\]]+?)\s*\]/i.exec(one);
    if (!match) continue;
    for (const path of await includedConfigFiles(folder, match[1])) {
      if (seen.has(path)) continue;
      seen.add(path);
      let file;
      try {
        file = await open(path);
      } catch (error) {
        continue;
      }
      const written = writeSection(file.lines, 0, file.lines.length, section, false);
      if (written) return { file, written };
      const deeper = await writeIncludedSection(file.lines, parentPath(path), section, open, seen, depth + 1);
      if (deeper) return deeper;
    }
  }
  return null;
}

/**
 * Where each of `sections` ([{ name, values, ifThere, ifNew }]) goes, worked out on the files as they are now:
 * [{ path, before, next, sections: [{ name, written, isNew }] }], one for each file that has one of them, so two sections
 * of one file are one write. `ifThere` only replaces a line, `ifNew` is added only with a new section.
 */
async function planConfigSections(sections) {
  const files = new Map();
  const open = async (path) => {
    if (!files.has(path)) {
      const before = await readConfigFresh(path);
      files.set(path, { path, before, lines: before.split("\n"), sections: [] });
    }
    return files.get(path);
  };
  for (const section of sections) {
    const main = await open(CONFIG_MAIN_FILE);
    const { lines } = main;
    const found = lines.findIndex((line) => CONFIG_AUTOSAVE_MARK.test(line));
    const mark = found < 0 ? lines.length : found;
    let file = main;
    let isNew = false;
    let written = (found >= 0 && writeSection(lines, mark + 1, lines.length, section, true)) || writeSection(lines, 0, mark, section, false);
    if (!written) {
      const included = await writeIncludedSection(lines.slice(0, mark), "", section, open, new Set([CONFIG_MAIN_FILE]), 0);
      if (included) ({ file, written } = included);
    }
    if (!written) {
      isNew = true;
      written = { ...section.values, ...section.ifNew };
      let end = mark;
      while (end > 0 && !lines[end - 1].trim()) end -= 1;
      lines.splice(end, mark - end, ...(end ? [""] : []), "[" + section.name + "]", ...Object.keys(written).map((key) => key + ": " + written[key]), "");
    }
    file.sections.push({ name: section.name, written, isNew });
  }
  return [...files.values()].filter((file) => file.sections.length).map((file) => ({ path: file.path, before: file.before, next: file.lines.join("\n"), sections: file.sections }));
}

/** Writes them (the version before each file is kept: Config › versions). Resolves to the files they are in. */
async function saveConfigSections(sections) {
  const plan = await planConfigSections(sections);
  for (const file of plan) {
    if (file.next === file.before) continue;
    await configVersionsApi.keep(file.path, file.before);
    await configFilesApi.save(file.path, file.next);
  }
  return plan.map((file) => file.path);
}
