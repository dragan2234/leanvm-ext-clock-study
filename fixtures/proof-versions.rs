use leanvm::{DecodeError, Proof, TreeProof};

#[test]
fn old_proof_envelopes_are_rejected_before_decoding_the_body() {
    for (magic, found, expected) in [(*b"LVMP", 17u16, 18u16), (*b"LVMZ", 1, 2), (*b"LVMT", 19, 20)] {
        let mut header = [0u8; 6];
        header[..4].copy_from_slice(&magic);
        header[4..].copy_from_slice(&found.to_le_bytes());

        let decoded = if magic == *b"LVMT" {
            TreeProof::from_bytes(&header).map(|_| ())
        } else {
            Proof::from_bytes(&header).map(|_| ())
        };
        assert_eq!(decoded, Err(DecodeError::UnsupportedVersion { found, expected }));

        header[4..].copy_from_slice(&expected.to_le_bytes());
        let decoded = if magic == *b"LVMT" {
            TreeProof::from_bytes(&header).map(|_| ())
        } else {
            Proof::from_bytes(&header).map(|_| ())
        };
        assert_eq!(decoded, Err(DecodeError::Malformed));
    }
}
