
impl Program {
    #[doc(hidden)]
    pub fn __issue414_lane_words(&self, stats: &Stats) -> usize {
        let taus = stats.counts.map(|rows| crate::log2_strict_usize(rows));
        Sizes::of(self.rv()).stack(&taus).1.committed_len()
    }
}
