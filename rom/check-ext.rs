#[cfg(test)]
mod issue414_phase3 {
    use super::*;
    use crate::tables::TableId;
    use flock::test_util::Witness;

    #[derive(Clone, Copy)]
    enum Design {
        PackedFlags,
        CarryMasks { route: bool },
        FixedBaseAccumulate { mask: bool },
    }

    fn carry_mask(c: &mut Builder, ptr: &[Wire; 64], bit: usize, port: usize) {
        c.output(port, bit, Wire::ONE);
        let mut carry = ptr[bit];
        c.output(port, bit + 1, carry);
        for (i, &wire) in ptr.iter().enumerate().skip(bit + 1).take(62 - bit) {
            carry = c.and_output(port, i + 1, wire, carry);
        }
    }

    fn build(slots: &[u32], design: Design) -> Circuit {
        let fixed = matches!(design, Design::FixedBaseAccumulate { .. });
        let packed = matches!(design, Design::PackedFlags);
        let route = matches!(design, Design::CarryMasks { route: true });
        let mask = matches!(
            design,
            Design::CarryMasks { .. } | Design::FixedBaseAccumulate { mask: true }
        );
        let mut input_widths = vec![64; 3];
        if !fixed {
            input_widths.push(2);
        }
        let mut output_widths = match design {
            Design::FixedBaseAccumulate { .. } => vec![],
            Design::PackedFlags => vec![2],
            Design::CarryMasks { .. } => vec![1, 1],
        };
        let address_start = 1 + output_widths.len();
        output_widths.extend(vec![64; if fixed { 4 } else { 6 }]);
        if route {
            output_widths.push(1);
        }

        let mut c = Clock::builder(slots, &input_widths, &output_widths);
        let first = 1 + slots.len();
        let pointers = [0, 1, 2].map(|i| c.input::<64>(first + i));
        let mut not_base = Wire::ZERO;
        if !fixed {
            let [accumulate, base] = c.input::<2>(first + 3);
            c.output(1, 0, accumulate);
            c.output(if packed { 1 } else { 2 }, usize::from(packed), base);
            not_base = c.not(base);
        }
        if route {
            let live = c.input::<{ Clock::CLOCK_BITS }>(0)[Clock::LIVE_BIT as usize];
            c.output(output_widths.len(), 0, live);
        }
        let mut port = address_start;
        for (i, ptr) in pointers.iter().enumerate() {
            if fixed && i == 1 {
                continue;
            }
            for bit in [3, 4] {
                if mask && i != 1 {
                    carry_mask(&mut c, ptr, bit, port);
                } else {
                    for (k, wire) in increment(&mut c, ptr, bit).into_iter().enumerate() {
                        if i == 1 {
                            c.and_output(port, k, not_base, wire);
                        } else {
                            c.output(port, k, wire);
                        }
                    }
                }
                port += 1;
            }
        }
        c.finish()
    }

    fn outputs<'a>(c: &Circuit, w: &'a Witness) -> &'a [u64] {
        &w.z[c.n_input_words()..c.const_pos() / 64]
    }

    #[test]
    fn clock_shapes_and_equivalence() {
        let slots = TableId::EXT.spec().slots();
        let remaining: Vec<_> = slots
            .iter()
            .copied()
            .filter(|slot| !(0..4).any(|i| *slot == Clock::limb_slot(i)))
            .collect();
        assert_eq!(remaining, [0, 1, 3, 8, 9, 10, 11, 12]);
        let current = Ext::clock_circuit(&slots);
        let baseline = Ext::clock_circuit(&remaining);
        let packed = build(&remaining, Design::PackedFlags);
        let masks = build(&remaining, Design::CarryMasks { route: false });
        let fused = build(&remaining, Design::CarryMasks { route: true });
        let fixed = build(&remaining, Design::FixedBaseAccumulate { mask: false });
        let narrowed_no_rom = build(&slots, Design::FixedBaseAccumulate { mask: true });
        for (name, c, expected) in [
            ("current", &current, 2495),
            ("phase2_short", &baseline, 2078),
            ("packed_flags", &packed, 2014),
            ("carry_masks", &masks, 1844),
            ("carry_masks_live_port", &fused, 1908),
            ("fixed_base_accumulate", &fixed, 1641),
            ("fixed_carry_masks_no_rom", &narrowed_no_rom, 1824),
        ] {
            assert_eq!(c.useful_bits(), expected);
            println!(
                "shape,{name},{},{},{}",
                c.useful_bits(),
                c.k_log(),
                (1 << c.k_log()) / 64
            );
        }

        let mut seed = 0x427e_5d41_d727_2ca9u64;
        let mut next = || {
            seed ^= seed << 13;
            seed ^= seed >> 7;
            seed ^= seed << 17;
            seed
        };
        let clock_limit = (1 << Clock::CLOCK_BITS) - 1;
        for row in 0..4096 {
            let mode = row / 4;
            let flags = (row % 4) as u64;
            let mut ts = next() & clock_limit & !(Clock::CYCLE - 1);
            if mode % 16 == 0 {
                ts = 0;
            }
            let prev: Vec<_> = remaining
                .iter()
                .enumerate()
                .map(|(i, &slot)| match (mode + i) % 7 {
                    0 => ts | u64::from(slot),
                    1 => (ts | u64::from(slot)).wrapping_sub(1) & clock_limit,
                    2 => (ts | u64::from(slot)).wrapping_add(1) & clock_limit,
                    3 => next() & clock_limit,
                    4 => (ts | u64::from(slot)) ^ Clock::SEED_CLOCK,
                    5 => 0,
                    _ => Clock::SEED_CLOCK,
                })
                .collect();
            let p = match mode % 16 {
                0 => [0, 0, 0],
                1 => [u64::MAX, u64::MAX - 7, u64::MAX - 15],
                2 => [7, 8, 16],
                3 => [0x1000, 0x2000, 0x3000],
                x => [next() ^ x as u64, next(), next()],
            };
            let mut inputs = vec![ts];
            inputs.extend_from_slice(&prev);
            inputs.extend(p);
            inputs.push(flags);
            let w = Witness::of_instance(&baseline, &inputs);
            let expected = outputs(&baseline, &w);
            assert_eq!(
                expected[0],
                (Clock { timestamp: ts }).step(&prev, &remaining)
            );
            let addresses = Ext::OFFSET_LIMBS.map(|k| Ext::bus_address(p, flags, k));
            assert_eq!(&expected[3..], &addresses);
            assert_eq!(&expected[1..3], &[flags & 1, flags >> 1]);

            let pw = Witness::of_instance(&packed, &inputs);
            let actual = outputs(&packed, &pw);
            assert_eq!(actual[0], expected[0]);
            assert_eq!(actual[1], flags);
            assert_eq!(&actual[2..], &addresses);

            for (c, route) in [(&masks, false), (&fused, true)] {
                let mw = Witness::of_instance(c, &inputs);
                let actual = outputs(c, &mw);
                assert_eq!(&actual[..3], &expected[..3]);
                for (i, &address) in addresses.iter().enumerate() {
                    let raw = actual[3 + i];
                    assert_eq!(if i / 2 == 1 { raw } else { raw ^ p[i / 2] }, address);
                }
                if route {
                    assert_eq!(actual[9], u64::from(ts & Clock::SEED_CLOCK != 0));
                }
            }

            if flags == Ext::ACCUMULATE | Ext::BASE {
                inputs.pop();
                let fw = Witness::of_instance(&fixed, &inputs);
                assert_eq!(
                    outputs(&fixed, &fw),
                    &[
                        expected[0],
                        addresses[0],
                        addresses[1],
                        addresses[4],
                        addresses[5]
                    ]
                );
                assert_eq!(&addresses[2..4], &[0, 0]);
                let full_prev: Vec<_> = slots
                    .iter()
                    .map(|slot| {
                        remaining
                            .iter()
                            .position(|k| k == slot)
                            .map_or(ts, |i| prev[i])
                    })
                    .collect();
                let mut full_inputs = vec![ts];
                full_inputs.extend_from_slice(&full_prev);
                full_inputs.extend(p);
                let nw = Witness::of_instance(&narrowed_no_rom, &full_inputs);
                let n = outputs(&narrowed_no_rom, &nw);
                assert_eq!(n[0], (Clock { timestamp: ts }).step(&full_prev, &slots));
                assert_eq!(
                    [n[1] ^ p[0], n[2] ^ p[0], n[3] ^ p[2], n[4] ^ p[2]],
                    [addresses[0], addresses[1], addresses[4], addresses[5]]
                );
            }
        }
        println!("cases,4096,1024");
    }
}
