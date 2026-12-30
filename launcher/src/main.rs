use std::{env, process::Command, process::ExitCode};

fn main() -> ExitCode {
    let default = if cfg!(windows) { "python" } else { "python3" };
    let python = env::var_os("PYZEST_PYTHON").unwrap_or_else(|| default.into());
    let mut command = Command::new(&python);
    command
        .arg("-c")
        .arg(include_str!("pyzest/__init__.py"))
        .args(env::args_os().skip(1));

    // Replace the launcher so signals and exit codes reach the caller directly.
    #[cfg(unix)]
    let error = {
        use std::os::unix::process::CommandExt;
        command.exec()
    };
    #[cfg(not(unix))]
    let error = match command.status() {
        Ok(status) => std::process::exit(status.code().unwrap_or(1)),
        Err(error) => error,
    };
    eprintln!("pyzest: could not start {python:?}: {error}");
    ExitCode::FAILURE
}
