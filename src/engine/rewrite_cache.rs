//! Positive Ruff parse verdicts only. A digest covers all bytecode-key inputs,
//! including source bytes, path, build and parser epoch. Never cache outcomes.
//! A concurrent replacement can lose hits, but cannot change eligibility.

use super::manifest_cache::{write_atomically, Digest};
use std::collections::HashSet;
use std::io::Read;
use std::path::Path;

// One compact file per project, at most 2 MiB of keys. Change this name
// when changing the wire format. The first digest covers the whole payload.
const FILE: &str = "rewrite-v1.bin";
const LIMIT: usize = 65_536;
const WIDTH: usize = std::mem::size_of::<Digest>();

pub(super) fn load(dir: &Path) -> HashSet<Digest> {
    let mut bytes = Vec::new();
    let Ok(file) = std::fs::File::open(dir.join(FILE)) else {
        return HashSet::new();
    };
    let max = WIDTH * (LIMIT + 1);
    if file.take(max as u64 + 1).read_to_end(&mut bytes).is_err()
        || bytes.len() > max
        || bytes.len() < WIDTH
        || bytes.len() % WIDTH != 0
    {
        return HashSet::new();
    }
    let (checksum, payload) = bytes.split_at(WIDTH);
    if checksum != blake3::hash(payload).as_bytes() {
        return HashSet::new();
    }
    payload.as_chunks::<WIDTH>().0.iter().copied().collect()
}

pub(super) fn publish(dir: &Path, old: HashSet<Digest>, plan: &[Option<Digest>]) {
    if plan.iter().flatten().all(|key| old.contains(key)) {
        return;
    }
    // Favor this invocation at capacity. Keep other keys for targeted reruns.
    let mut bytes = vec![0; WIDTH];
    let mut seen = HashSet::new();
    for key in plan.iter().flatten().copied().chain(old) {
        if seen.insert(key) {
            bytes.extend_from_slice(&key);
            if seen.len() == LIMIT {
                break;
            }
        }
    }
    let checksum = blake3::hash(&bytes[WIDTH..]);
    bytes[..WIDTH].copy_from_slice(checksum.as_bytes());
    let _ = write_atomically(&dir.join(FILE), &bytes);
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn corruption_and_unwritable_paths_are_misses() {
        let tmp = tempfile::TempDir::new().unwrap();
        let dir = tmp.path();
        publish(dir, HashSet::new(), &[Some([3; WIDTH])]);
        assert!(load(dir).contains(&[3; WIDTH]));
        let path = dir.join(FILE);
        std::fs::write(&path, [0; 2 * WIDTH]).unwrap();
        assert!(load(dir).is_empty());
        publish(&path, HashSet::new(), &[Some([3; WIDTH])]);
        assert!(load(&path).is_empty());
    }
}
