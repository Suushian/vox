//! C ABI shim around the tinyasr Rust library, for Vox (Python + ctypes).
//!
//! Everything here is deliberately small: load a pack, transcribe one chunk of
//! 16 kHz mono float audio with the full-context pass, and optionally detect
//! the spoken language among a set of candidates with tinylid.  Memory that
//! crosses the ABI is freed through the matching `*_free` function.

use std::ffi::{c_char, CStr, CString};
use std::path::Path;
use std::ptr::null_mut;
use std::slice;

use tinyasr::{lid, Models, Transcription};

/// Opaque handle owned by Python: a loaded recognizer + VAD (+ optional tinypar).
pub struct VoxModels {
    models: Models,
}

/// Opaque handle owned by Python: the tinylid model (+ VAD).
pub struct VoxLid {
    model: lid::Model,
}

fn write_err(err: *mut c_char, err_len: usize, message: &str) {
    if err.is_null() || err_len == 0 {
        return;
    }
    let bytes = message.as_bytes();
    let mut take = bytes.len().min(err_len - 1);
    // Never cut a UTF-8 sequence in half.
    while take > 0 && !message.is_char_boundary(take) {
        take -= 1;
    }
    unsafe {
        std::ptr::copy_nonoverlapping(bytes.as_ptr(), err as *mut u8, take);
        *err.add(take) = 0;
    }
}

/// Borrow a NUL-terminated C string.  `None` for NULL or invalid UTF-8.
unsafe fn borrow_str<'a>(ptr: *const c_char) -> Option<&'a str> {
    if ptr.is_null() {
        return None;
    }
    CStr::from_ptr(ptr).to_str().ok()
}

/// Hand a Rust string to the caller (freed with `vox_tinyasr_string_free`).
fn into_c_string(text: String) -> *mut c_char {
    match CString::new(text) {
        Ok(value) => value.into_raw(),
        Err(_) => null_mut(),
    }
}

// ---------------------------------------------------------------------- info

/// Version of the bundled tinyasr library / model format (10 at the time of writing).
#[no_mangle]
pub extern "C" fn vox_tinyasr_version() -> u32 {
    tinyasr::version()
}

/// Free a string returned by this library.
#[no_mangle]
pub unsafe extern "C" fn vox_tinyasr_string_free(text: *mut c_char) {
    if !text.is_null() {
        drop(CString::from_raw(text));
    }
}

// -------------------------------------------------------------------- models

/// Load a recognizer pack (`asr_path`, an uncompressed `.tzf` file) and the
/// Silero VAD (`vad_path`, `silero_vad.onnx`).  `para_path` may be NULL or
/// empty to disable paragraph formatting (`tinypar.tpar`).  `threads` > 1 lets
/// tinyasr split the bigger matrix steps across its own worker threads.
///
/// Returns NULL on failure with a message in `err`.
#[no_mangle]
pub unsafe extern "C" fn vox_tinyasr_models_load(
    asr_path: *const c_char,
    vad_path: *const c_char,
    para_path: *const c_char,
    threads: u32,
    err: *mut c_char,
    err_len: usize,
) -> *mut VoxModels {
    let Some(asr) = borrow_str(asr_path) else {
        write_err(err, err_len, "asr model path is missing or not UTF-8");
        return null_mut();
    };
    let Some(vad) = borrow_str(vad_path) else {
        write_err(err, err_len, "vad model path is missing or not UTF-8");
        return null_mut();
    };

    let mut models = match Models::load_file(Path::new(asr), Path::new(vad)) {
        Ok(models) => models,
        Err(message) => {
            write_err(err, err_len, message);
            return null_mut();
        }
    };

    if let Some(para) = borrow_str(para_path) {
        if !para.is_empty() {
            if let Err(message) = models.set_para_file(Some(Path::new(para))) {
                write_err(err, err_len, message);
                return null_mut();
            }
        }
    }

    if threads > 1 {
        models.set_threads(threads as usize);
    }

    Box::into_raw(Box::new(VoxModels { models }))
}

#[no_mangle]
pub unsafe extern "C" fn vox_tinyasr_models_free(models: *mut VoxModels) {
    if !models.is_null() {
        drop(Box::from_raw(models));
    }
}

/// Streaming chunk length of the loaded recognizer, in milliseconds (0 for NULL).
#[no_mangle]
pub unsafe extern "C" fn vox_tinyasr_models_chunk_ms(models: *const VoxModels) -> u32 {
    match models.as_ref() {
        Some(handle) => handle.models.chunk_ms(),
        None => 0,
    }
}

/// Comma-separated language codes the model knows ("en,fa"), or NULL.
/// Free with `vox_tinyasr_string_free`.
#[no_mangle]
pub unsafe extern "C" fn vox_tinyasr_models_langs(models: *const VoxModels) -> *mut c_char {
    match models.as_ref() {
        Some(handle) => into_c_string(handle.models.langs().join(",")),
        None => null_mut(),
    }
}

// ------------------------------------------------------------- transcription

/// Transcribe one piece of finished audio (16 kHz mono f32, [-1, 1]) with the
/// full-context pass, in exactly one language (`lang` must be one of the
/// model's codes, e.g. "en" or "fa").  `beam` 0 uses the default (4); 1 is
/// greedy and fastest.  Returns a newly allocated UTF-8 string (possibly
/// empty) or NULL on error, with the reason in `err`.
#[no_mangle]
pub unsafe extern "C" fn vox_tinyasr_transcribe(
    models: *const VoxModels,
    lang: *const c_char,
    pcm: *const f32,
    n: usize,
    beam: u32,
    err: *mut c_char,
    err_len: usize,
) -> *mut c_char {
    let Some(handle) = models.as_ref() else {
        write_err(err, err_len, "model handle is NULL");
        return null_mut();
    };
    let Some(lang) = borrow_str(lang) else {
        write_err(err, err_len, "language code is missing or not UTF-8");
        return null_mut();
    };
    if pcm.is_null() && n > 0 {
        write_err(err, err_len, "audio pointer is NULL");
        return null_mut();
    }
    let audio: &[f32] = if n == 0 {
        &[]
    } else {
        slice::from_raw_parts(pcm, n)
    };

    let beam = if beam == 0 { tinyasr::DEFAULT_BEAM } else { beam as usize };
    let mut transcription = match Transcription::new(&handle.models, lang, beam) {
        Ok(transcription) => transcription,
        Err(message) => {
            write_err(err, err_len, &message);
            return null_mut();
        }
    };

    transcription.push(audio);
    transcription.finish();

    let mut text = String::new();
    while let Some(words) = transcription.next() {
        for word in words {
            if !text.is_empty() && !word.join {
                text.push(' ');
            }
            text.push_str(&word.text);
        }
    }
    into_c_string(text)
}

// -------------------------------------------------------- language detection

/// Load `tinylid.bin` (`path`) and optionally the Silero VAD bytes (`vad_path`,
/// NULL/empty to skip VAD filtering).  Returns NULL on failure with a message
/// in `err`.
#[no_mangle]
pub unsafe extern "C" fn vox_tinyasr_lid_load(
    path: *const c_char,
    vad_path: *const c_char,
    threads: u32,
    err: *mut c_char,
    err_len: usize,
) -> *mut VoxLid {
    let Some(path) = borrow_str(path) else {
        write_err(err, err_len, "tinylid path is missing or not UTF-8");
        return null_mut();
    };
    let mut model = match lid::Model::from_file(Path::new(path)) {
        Ok(model) => model,
        Err(message) => {
            write_err(err, err_len, message);
            return null_mut();
        }
    };
    if let Some(vad) = borrow_str(vad_path) {
        if !vad.is_empty() {
            match std::fs::read(vad) {
                Ok(bytes) => {
                    if let Err(message) = model.set_vad(&bytes) {
                        write_err(err, err_len, message);
                        return null_mut();
                    }
                }
                Err(_) => {
                    write_err(err, err_len, "vad file: cannot read");
                    return null_mut();
                }
            }
        }
    }
    if threads > 1 {
        model.set_threads(threads as usize);
    }
    Box::into_raw(Box::new(VoxLid { model }))
}

#[no_mangle]
pub unsafe extern "C" fn vox_tinyasr_lid_free(lid: *mut VoxLid) {
    if !lid.is_null() {
        drop(Box::from_raw(lid));
    }
}

/// Pick the spoken language among `candidates` (comma-separated codes the
/// recognizer accepts, e.g. "en,fa").  Writes the chosen code into `out_lang`
/// (NUL-terminated) and its probability into `out_prob`.  Returns 1 when a
/// language was picked (no speech in the audio returns 0).
#[no_mangle]
pub unsafe extern "C" fn vox_tinyasr_lid_detect(
    lid: *mut VoxLid,
    pcm: *const f32,
    n: usize,
    candidates: *const c_char,
    out_lang: *mut c_char,
    out_lang_len: usize,
    out_prob: *mut f32,
) -> i32 {
    let Some(handle) = lid.as_ref() else {
        return 0;
    };
    if pcm.is_null() || n == 0 || out_lang.is_null() || out_lang_len == 0 {
        return 0;
    }
    let audio = slice::from_raw_parts(pcm, n);
    let list: Vec<&str> = borrow_str(candidates)
        .unwrap_or("")
        .split(',')
        .map(|code| code.trim())
        .filter(|code| !code.is_empty())
        .collect();

    match handle.model.detect(audio, &list) {
        Some((lang, probability)) => {
            // `lang` always comes from `list`, which is ASCII language codes.
            let bytes = lang.as_bytes();
            let take = bytes.len().min(out_lang_len - 1);
            std::ptr::copy_nonoverlapping(bytes.as_ptr(), out_lang as *mut u8, take);
            *out_lang.add(take) = 0;
            if !out_prob.is_null() {
                *out_prob = probability;
            }
            1
        }
        None => 0,
    }
}
