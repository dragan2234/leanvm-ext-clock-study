use std::{
    cell::RefCell,
    sync::Mutex,
    time::{Duration, Instant},
};
use tracing::{Id, Subscriber};
use tracing_subscriber::{layer::{Context, Layer, SubscriberExt}, registry::LookupSpan};

thread_local! {
    static ENTERS: RefCell<Vec<Instant>> = const { RefCell::new(Vec::new()) };
}

static TIMES: Mutex<Vec<(String, Duration)>> = Mutex::new(Vec::new());

struct Clock;

impl<S: Subscriber + for<'a> LookupSpan<'a>> Layer<S> for Clock {
    fn on_enter(&self, _: &Id, _: Context<'_, S>) {
        ENTERS.with_borrow_mut(|spans| spans.push(Instant::now()));
    }

    fn on_exit(&self, id: &Id, ctx: Context<'_, S>) {
        let elapsed = ENTERS.with_borrow_mut(|spans| spans.pop().unwrap().elapsed());
        let scope = ctx.span(id).unwrap().scope().from_root()
            .map(|s| s.name()).collect::<Vec<_>>().join("/");
        if scope.starts_with("Prove/") || scope == "Prove" {
            TIMES.lock().unwrap().push((scope, elapsed));
        }
    }
}

pub fn install() {
    tracing::subscriber::set_global_default(tracing_subscriber::registry().with(Clock)).unwrap();
}

pub fn emit() {
    for (scope, elapsed) in std::mem::take(&mut *TIMES.lock().unwrap()) {
        eprintln!("span\t{scope}\t{}", elapsed.as_nanos());
    }
}
