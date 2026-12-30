use std::os::unix::process::CommandExt;

pub const DEFAULT_PYTHON: &str = "python3";

/// Replace this process so the caller receives Python's signals and status.
pub fn launch(mut command: std::process::Command) -> std::io::Error {
    command.exec()
}
