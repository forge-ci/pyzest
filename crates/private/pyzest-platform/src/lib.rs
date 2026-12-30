//! Native process operations. Keep the selected module private.
std::cfg_select! {
    target_os = "windows" => {
        mod platform_win;
        pub(crate) use platform_win as platform_imp;
    }
    target_os = "linux" => {
        #[path = "platform_unix.rs"]
        mod platform_linux;
        pub(crate) use platform_linux as platform_imp;
    }
    target_os = "macos" => {
        #[path = "platform_unix.rs"]
        mod platform_macos;
        pub(crate) use platform_macos as platform_imp;
    }
}

pub use platform_imp::{launch, DEFAULT_PYTHON};
