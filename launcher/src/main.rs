use std::{env, process::Command, process::ExitCode};

fn main() -> ExitCode {
    let python =
        env::var_os("PYZEST_PYTHON").unwrap_or_else(|| pyzest_platform::DEFAULT_PYTHON.into());
    let mut command = Command::new(&python);
    command
        .arg("-c")
        .arg(concat!(
            include_str!("pyzest/platforms/__init__.py"),
            "\n",
            include_str!("pyzest/__init__.py")
        ))
        .args(env::args_os().skip(1));

    let error = pyzest_platform::launch(command);
    eprintln!("pyzest: could not start {python:?}: {error}");
    ExitCode::FAILURE
}
