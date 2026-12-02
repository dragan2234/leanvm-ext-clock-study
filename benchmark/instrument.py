#!/usr/bin/env python3
"""Add coarse profiler spans to disposable copies of the two harness trees."""
from pathlib import Path
import shutil
import sys

root = Path(sys.argv[1])
kit = Path(__file__).resolve().parent
core = root / "crates/leanvm_core/src"
host = root / "programs/leanda/host"

def edit(path, anchor, new):
    s = path.read_text()
    assert s.count(anchor) == 1, (path, anchor)
    path.write_text(s.replace(anchor, new))

edit(host/"Cargo.toml", "parallel.workspace = true",
     "parallel.workspace = true\ntracing.workspace = true\ntracing-subscriber.workspace = true")
shutil.copyfile(kit/"profile-layer.rs", host/"tests/issue414_profile.inc.rs")
harness = host/"tests/issue414_bench.rs"
edit(harness, "fn main() {", '''#[path = "issue414_profile.inc.rs"]
mod profile;

fn main() {
    profile::install();''')
edit(harness, "    fs::write(Path::new", "    profile::emit();\n    fs::write(Path::new")

edit(core/"cpu/witness.rs", ".map(|f| f.tables(trace, p, windows[q_column(f)]))", '''.map(|f| {
                    if f.table() == TableId::EXT {
                        info_span!("Build EXT clock").in_scope(|| f.tables(trace, p, windows[q_column(f)]))
                    } else {
                        f.tables(trace, p, windows[q_column(f)])
                    }
                })''')
# The layout writes each owner's state/bytecode/register tuples first, then
# its nine EXT limb tuples in order. Both bus sides preserve that order.
edit(core/"bus/leaves.rs", "    for (b, blk) in blocks.iter().enumerate() {", '''    let ext = Some(crate::tables::TableId::EXT.index());
    let ext_blocks = blocks.iter().filter(|b| b.owner == ext).count();
    let mut ext_seen = 0;
    for (b, blk) in blocks.iter().enumerate() {
        let _span = if blk.owner == ext {
            let limb = ext_seen.checked_sub(ext_blocks - 9);
            ext_seen += 1;
            match limb {
                Some(1 | 2 | 7 | 8) => tracing::info_span!("EXT ordinary offsets"),
                Some(4 | 5) => tracing::info_span!("EXT conditional b offsets"),
                Some(_) => tracing::info_span!("EXT base pointers"),
                None => tracing::info_span!("EXT other tuples"),
            }.entered()
        } else {
            tracing::Span::none().entered()
        };'''.replace("let mut ext_seen = 0;", "let mut ext_seen = 0usize;"))
