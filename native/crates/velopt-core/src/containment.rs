//! Keeping a panic inside one call.

use std::panic::{AssertUnwindSafe, catch_unwind};

/// Runs `work` and returns its answer, or `None` when it declined or panicked.
///
/// A panic still prints its message through the panic hook, so it is not hidden. What the closure
/// was changing when it panicked is lost: pass it only data that is dropped or not looked at again.
///
/// This contains panics and nothing else. A stack overflow, an abort, running out of memory or a
/// memory fault ends the whole process, and so does any panic in a program that is compiled with
/// `panic = "abort"`.
///
/// ```
/// use velopt_core::containment::contained;
///
/// assert_eq!(contained(|| Some(2 + 2)), Some(4));
/// assert_eq!(contained(|| None::<i32>), None);
/// ```
pub fn contained<T>(work: impl FnOnce() -> Option<T>) -> Option<T> {
    catch_unwind(AssertUnwindSafe(work)).unwrap_or(None)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_panic_becomes_no_answer_and_the_next_call_works() {
        let empty: Vec<i32> = Vec::new();
        let at = empty.len();
        assert_eq!(contained(|| Some(empty[at])), None);
        assert_eq!(contained(|| Some(1)), Some(1));
    }

    #[test]
    fn what_the_closure_owned_is_dropped() {
        let shared = std::sync::Arc::new(());
        let inside = shared.clone();
        let answer: Option<()> = contained(move || {
            let _inside = inside;
            panic!("expected by this test")
        });
        assert_eq!(answer, None);
        assert_eq!(std::sync::Arc::strong_count(&shared), 1);
    }
}
