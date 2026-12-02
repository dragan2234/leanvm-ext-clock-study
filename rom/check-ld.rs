#[cfg(test)]
mod issue414_phase3 {
    use super::*;
    use crate::tables::Clock;
    use flock::test_util::Witness;

    #[test]
    fn fused_rom_ld_shape_and_equivalence() {
        let slots = [Clock::REG_SLOTS[0], Clock::REG_SLOTS[2]];
        let mut c = Clock::builder(&slots, &[64, 64, 64], &[1, 64, 64]);
        let live = c.input::<{ Clock::CLOCK_BITS }>(0)[Clock::LIVE_BIT as usize];
        let first = 1 + slots.len();
        let [v1, imm, cell] = [0, 1, 2].map(|i| c.input::<64>(first + i));
        let address = c.add_wrapping(&v1, &imm);
        c.output(1, 0, live);
        for bit in 0..64 {
            c.and_output(2, bit, live, address[bit]);
            c.and_output(3, bit, live, cell[bit]);
        }
        let c = c.finish();
        assert_eq!(c.k_log(), 10);
        println!(
            "shape,fused_rom_ld,{},{},{}",
            c.useful_bits(),
            c.k_log(),
            (1 << c.k_log()) / 64
        );

        let operands: [u64; 10] = [0, 1, 7, 8, 15, 16, 63, u64::MAX - 7, u64::MAX, 1 << 63];
        let mut cases = 0;
        for ts in [0, Clock::CLOCK_START, Clock::CLOCK_START + 4 * Clock::CYCLE] {
            for prev in [[0, 0], [Clock::SEED_CLOCK; 2], [ts, ts + 3]] {
                for v1 in operands {
                    for imm in operands {
                        let cell = v1 ^ !imm;
                        let w = Witness::of_instance(&c, &[ts, prev[0], prev[1], v1, imm, cell]);
                        let actual = &w.z[c.n_input_words()..c.const_pos() / 64];
                        let live = ts & Clock::SEED_CLOCK != 0;
                        let (addr, value) = Ld { v1, imm, cell }.eval();
                        let expected = [
                            (Clock { timestamp: ts }).step(&prev, &slots),
                            u64::from(live),
                            if live { addr } else { 0 },
                            if live { value } else { 0 },
                        ];
                        assert_eq!(actual, expected);
                        cases += 1;
                    }
                }
            }
        }
        println!("ld_cases,{cases}");
    }
}
