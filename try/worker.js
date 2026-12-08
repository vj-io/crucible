// Runs click's hidden tests in Pyodide, off the page's main thread.
// Messages in:  {type: "run", id, base, files, patch, targets}
// Messages out: {type: "log", text} | {type: "done", id, results, output, applied} | {type: "error", id, error}
importScripts("https://cdn.jsdelivr.net/pyodide/v0.26.2/full/pyodide.js");

let ready = null;
let baseZip = null;

async function boot() {
  postMessage({ type: "log", text: "Loading Python (WebAssembly)…" });
  const py = await loadPyodide();
  await py.loadPackage(["micropip"]);
  postMessage({ type: "log", text: "Installing pytest…" });
  await py.pyimport("micropip").install("pytest");
  const ver = py.runPython("import pytest; pytest.__version__");
  baseZip = await (await fetch("click-base.zip")).arrayBuffer();
  py.FS.writeFile("/applypatch.py", await (await fetch("applypatch.py")).text());
  postMessage({ type: "log", text: `Pyodide ${py.version} with pytest ${ver} ready.` });
  return py;
}

const RUN = `
import importlib, io, json, os, shutil, sys
import xml.etree.ElementTree as ET
# Fresh tree and a fresh import of click for every run.
for name, mod in list(sys.modules.items()):
    path = getattr(mod, "__file__", None) or ""
    if path.startswith("/work") or name == "click" or name.startswith("click."):
        del sys.modules[name]
if "/" not in sys.path:
    sys.path.insert(0, "/")
import applypatch
work = WORK
sys.path[:] = [p for p in sys.path if not p.startswith("/work")]
sys.path.insert(0, work + "/src")
os.chdir(work)
for name, text in json.loads(FILES).items():
    with open(os.path.join(work, "tests", name), "w", encoding="utf-8") as f:
        f.write(text)
applied = []
outside = []
if PATCH.strip():
    # As in Harbor's separate verifier, only the agent's src/ reaches the tests.
    applied = applypatch.apply(PATCH, work, only_prefix="src/", skipped=outside)
importlib.invalidate_caches()
import pytest
buf = io.StringIO()
old_out, old_err = sys.stdout, sys.stderr
sys.stdout = sys.stderr = buf
try:
    pytest.main(["-q", "-p", "no:cacheprovider", "-p", "no:randomly", "--tb=short",
                 "--junitxml=" + work + "/junit.xml", "--continue-on-collection-errors",
                 *json.loads(TARGETS)])
finally:
    sys.stdout, sys.stderr = old_out, old_err
results = {}
root = ET.parse(work + "/junit.xml").getroot()
for c in root.iter("testcase"):
    tid = (c.get("classname") or "") + "::" + (c.get("name") or "")
    fail = c.find("failure") if c.find("failure") is not None else c.find("error")
    if fail is not None:
        results[tid] = ["failed", ((fail.get("message") or "") + "\\n" + (fail.text or ""))[:1500]]
    elif c.find("skipped") is not None:
        results[tid] = ["skipped", ""]
    else:
        results[tid] = ["passed", ""]
json.dumps({"results": results, "output": buf.getvalue()[-4000:], "applied": applied, "outside": outside})
`;

let runs = 0;
onmessage = async (ev) => {
  const msg = ev.data;
  if (msg.type !== "run") return;
  try {
    ready = ready || boot();
    const py = await ready;
    runs += 1;
    const work = `/work${runs}`;
    py.unpackArchive(baseZip, "zip", { extractDir: work });
    py.globals.set("WORK", work);
    py.globals.set("FILES", JSON.stringify(msg.files));
    py.globals.set("PATCH", msg.patch || "");
    py.globals.set("TARGETS", JSON.stringify(msg.targets));
    postMessage({ type: "log", text: msg.patch ? "Applying the patch and running the tests…" : "Running the tests on unmodified click…" });
    const out = JSON.parse(py.runPython(RUN));
    try { py.runPython(`import shutil; shutil.rmtree(${JSON.stringify(work)}, ignore_errors=True)`); } catch (e) { /* best effort */ }
    postMessage({ type: "done", id: msg.id, ...out });
  } catch (e) {
    postMessage({ type: "error", id: msg.id, error: String(e && e.message ? e.message : e) });
  }
};
