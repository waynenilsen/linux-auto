// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Wayne Nilsen

//! Hand-written `extern "C"` bindings matching `include/linux_auto.h`.
//! Build: `rustc examples/ffi_rust/main.rs -o examples/ffi_rust/demo -L lib -llinux_auto`

#![allow(non_camel_case_types)]

use std::ffi::{c_char, CStr};
use std::ptr;

pub type la_error_t = i32;

#[repr(C)]
pub struct la_buffer_t {
    pub data: *mut u8,
    pub len: usize,
}

#[repr(C)]
pub struct la_config_t {
    _opaque: [u8; 0],
}

#[repr(C)]
pub struct la_session_t {
    _opaque: [u8; 0],
}

#[link(name = "linux_auto")]
extern "C" {
    fn la_thread_enter() -> i32;
    fn la_thread_leave();
    fn la_version() -> *const c_char;
    fn la_abi_version() -> u32;
    fn la_last_error() -> la_error_t;
    fn la_error_string(err: la_error_t) -> *const c_char;
    fn la_config_default() -> *mut la_config_t;
    fn la_config_destroy(cfg: *mut la_config_t);
    fn la_config_set_size(cfg: *mut la_config_t, width: u32, height: u32) -> la_error_t;
    fn la_config_set_cert_dir(cfg: *mut la_config_t, dir: *const c_char) -> la_error_t;
    fn la_session_create(cfg: *const la_config_t) -> *mut la_session_t;
    fn la_session_destroy(s: *mut la_session_t);
    fn la_session_state(s: *const la_session_t) -> i32;
    fn la_aap_encode_message(
        channel: u8,
        control: bool,
        id: u16,
        body: *const u8,
        body_len: usize,
        out: *mut la_buffer_t,
    ) -> la_error_t;
    fn la_free_buffer(buf: *mut la_buffer_t);
}

fn cstr<'a>(p: *const c_char) -> &'a str {
    if p.is_null() {
        ""
    } else {
        unsafe { CStr::from_ptr(p).to_str().unwrap_or("") }
    }
}

fn main() {
    unsafe {
        assert_eq!(la_thread_enter(), 0);
        let ver = cstr(la_version());
        println!("linux-auto {ver} (abi {})", la_abi_version());
        assert!(!ver.is_empty());
        assert_eq!(la_abi_version(), 2);

        let cfg = la_config_default();
        assert!(!cfg.is_null(), "{}", cstr(la_error_string(la_last_error())));
        assert_eq!(la_config_set_size(cfg, 1280, 720), 0);
        let dir = std::ffi::CString::new("/tmp/linux-auto-certs").unwrap();
        assert_eq!(la_config_set_cert_dir(cfg, dir.as_ptr()), 0);

        let body: [u8; 4] = [0, 1, 0, 7];
        let mut wire = la_buffer_t {
            data: ptr::null_mut(),
            len: 0,
        };
        let rc = la_aap_encode_message(0, false, 1, body.as_ptr(), body.len(), &mut wire);
        assert_eq!(rc, 0, "{}", cstr(la_error_string(la_last_error())));
        assert!(wire.len >= 6);
        println!("aap version-request frame: {} bytes", wire.len);
        la_free_buffer(&mut wire);

        let session = la_session_create(cfg);
        assert!(
            !session.is_null(),
            "{}",
            cstr(la_error_string(la_last_error()))
        );
        println!("session state {}", la_session_state(session));
        la_session_destroy(session);
        la_config_destroy(cfg);
        la_thread_leave();
    }
}
