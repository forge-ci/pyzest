pub const DEFAULT_PYTHON: &str = "python";

pub fn launch(mut command: std::process::Command) -> std::io::Error {
    match command.status() {
        Ok(status) => std::process::exit(status.code().unwrap_or(1)),
        Err(error) => error,
    }
}

use std::sync::Mutex;
use std::{
    path::{Path, PathBuf},
    process::Child,
};
/// A Windows job object holding exactly one worker, configured to kill everything in it
/// when the last handle closes.
///
/// **This is the whole process-tree lifetime story, and it fixes two separate leaks.**
///
/// * `Child::kill` terminates the worker and *only* the worker. A test that started a
///   server, a reloader or a helper interpreter leaves that grandchild running: the Phase
///   4b profile found four of werkzeug's `live_apps/run.py` reloaders alive eleven hours
///   after the sweep that started them, burning ~0.2 cores apiece and quietly poisoning
///   every subsequent measurement. Closing a job with `KILL_ON_JOB_CLOSE` terminates every
///   process in it, and a process added to a job cannot escape it — the grandchildren are
///   in the job because their parent was.
/// * A killed, crashed or `Ctrl-C`'d orchestrator never runs `Worker::drop` at all. The
///   OS closes its handles regardless, so the job closes, so the pool dies with it. That
///   is issue #140, and it is a property of the handle rather than of any cleanup code
///   this crate could be trusted to reach.
///
/// Failure to create or assign is **not** fatal: the job is a containment improvement over
/// `kill`, not a prerequisite for running tests, and an environment that refuses it (an
/// outer job that forbids nesting, a sandbox) must still be able to run a suite.
pub struct JobObject(std::os::windows::io::RawHandle);

/// Every open worker job's handle, so [`terminate_workers`] can end the pool from the thread
/// that waits on it: a worker stuck in a long C call never sees its own Ctrl-C.  A handle is
/// added by [`JobObject::adopt`] and removed by [`JobObject::close`] *under the lock, before
/// it is closed*, so nothing here is ever a closed (or reused) handle.
static LIVE_JOBS: Mutex<Vec<usize>> = Mutex::new(Vec::new());

/// End every worker and everything it started, now: the run's answer to a Ctrl-C the workers
/// did not act on.  Each worker thread then reads EOF and ends as it would for a dead worker.
pub fn terminate_workers() {
    use windows_sys::Win32::System::JobObjects::TerminateJobObject;
    let jobs = LIVE_JOBS
        .lock()
        .unwrap_or_else(std::sync::PoisonError::into_inner);
    for &job in jobs.iter() {
        // SAFETY: the handle is open while it is in `LIVE_JOBS` (see the static's docs), and
        // the lock is held for the call.
        unsafe {
            TerminateJobObject(job as _, 2);
        }
    }
}

/// SAFETY: a Win32 `HANDLE` is a process-wide token, not a thread-affine resource, and
/// this one is owned exclusively by the `Worker` that holds it — which `execute` moves
/// into a scoped thread.  Only `Send` is claimed: the handle is never shared by reference.
unsafe impl Send for JobObject {}

impl JobObject {
    /// Put `child` in a fresh kill-on-close job. `None` if the OS refused at any step, in
    /// which case the worker is reaped the old way and nothing else changes.
    pub fn adopt(child: &Child) -> Option<Self> {
        use std::os::windows::io::AsRawHandle;
        use windows_sys::Win32::System::JobObjects::{
            AssignProcessToJobObject, CreateJobObjectW, JobObjectExtendedLimitInformation,
            SetInformationJobObject, JOBOBJECT_EXTENDED_LIMIT_INFORMATION,
            JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE,
        };

        // SAFETY: every call below is a documented Win32 entry point given a handle this
        // function owns (or, for `child`, one that outlives the call). The
        // `JOBOBJECT_EXTENDED_LIMIT_INFORMATION` passed to `SetInformationJobObject` is
        // zeroed and sized by `size_of`, which is exactly the contract that API states.
        unsafe {
            let job = CreateJobObjectW(std::ptr::null(), std::ptr::null());
            if job.is_null() {
                return None;
            }
            let mut limits: JOBOBJECT_EXTENDED_LIMIT_INFORMATION = std::mem::zeroed();
            limits.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE;
            let set = SetInformationJobObject(
                job,
                JobObjectExtendedLimitInformation,
                std::ptr::from_mut(&mut limits).cast(),
                u32::try_from(std::mem::size_of::<JOBOBJECT_EXTENDED_LIMIT_INFORMATION>())
                    .unwrap_or(0),
            );
            // Without the limit the job would be an inert grouping that kills nothing, so
            // it is not worth keeping: drop back to plain `kill` rather than pretend.
            if set == 0 || AssignProcessToJobObject(job, child.as_raw_handle() as _) == 0 {
                windows_sys::Win32::Foundation::CloseHandle(job);
                return None;
            }
            LIVE_JOBS
                .lock()
                .unwrap_or_else(std::sync::PoisonError::into_inner)
                .push(job as usize);
            Some(Self(job as _))
        }
    }

    /// Close the handle, which is what terminates the job's processes.
    pub fn close(&mut self) {
        if !self.0.is_null() {
            let mut live = LIVE_JOBS
                .lock()
                .unwrap_or_else(std::sync::PoisonError::into_inner);
            live.retain(|&job| job != self.0 as usize);
            // SAFETY: the handle came from `CreateJobObjectW` above, is owned here, and is
            // nulled immediately so it can never be closed twice. It left `LIVE_JOBS` above,
            // under the lock still held, so `terminate_workers` cannot be using it.
            unsafe {
                windows_sys::Win32::Foundation::CloseHandle(self.0 as _);
            }
            self.0 = std::ptr::null_mut();
        }
    }
}

impl Drop for JobObject {
    fn drop(&mut self) {
        self.close();
    }
}

pub const VENV_PYTHON: &str = ".venv/Scripts/python.exe";
pub const TEST_ROOT: &str = r"C:\repo";
pub const EXIT_LABEL: &str = "exit code";
pub fn env_marker(c: char) -> bool {
    matches!(c, '$' | '%')
}
pub fn sort_dirs(paths: &mut [PathBuf]) {
    paths.sort_by_key(|path| path.to_string_lossy().to_lowercase());
}
pub fn worker_python(
    python: &str,
    envs: &mut Vec<(String, String)>,
    base: impl FnOnce() -> Option<String>,
) -> String {
    if let Some(exe) = base() {
        envs.push(("__PYVENV_LAUNCHER__".into(), python.into()));
        return exe;
    }
    python.into()
}
pub fn to_posix(path: &Path) -> String {
    path.to_string_lossy().replace('\\', "/")
}
pub fn normcase(s: &str) -> std::borrow::Cow<'_, str> {
    std::borrow::Cow::Owned(s.replace('/', "\\").to_lowercase())
}

#[macro_export]
macro_rules! win_test {
    ($item:item) => {
        $item
    };
}

#[macro_export]
macro_rules! unix_test {
    ($item:item) => {
        #[ignore = "requires unix"]
        $item
    };
}
pub const TEST_ROOT_POSIX: &str = "C:/repo";
