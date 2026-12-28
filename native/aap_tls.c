// SPDX-License-Identifier: GPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 Wayne Nilsen

// TLS 1.2 memory-BIO shim for Android Auto Protocol.
// Blood's pkg/tls speaks TLS 1.3 only and has no client-certificate auth, while
// AAP carries TLS 1.2 records inside control messages and encrypts each frame
// as its own TLS record. OpenSSL supplies that missing protocol surface.
#include <openssl/asn1.h>
#include <openssl/bio.h>
#include <openssl/err.h>
#include <openssl/evp.h>
#include <openssl/pem.h>
#include <openssl/ssl.h>
#include <openssl/x509.h>
#include <stdio.h>
#include <stdint.h>
#include <string.h>

#define AAP_TLS_SLOTS 32

typedef struct {
    SSL_CTX *ctx;
    SSL *ssl;
    BIO *rbio;
    BIO *wbio;
    int used;
    int done;
    int last_alert;
    int peer_required;
    int peer_rejected;
} AapTls;

static AapTls slots[AAP_TLS_SLOTS];
static int ssl_ready = 0;

static void ensure_ssl(void) {
    if (!ssl_ready) {
        OPENSSL_init_ssl(0, NULL);
        ssl_ready = 1;
    }
}

static int load_pem_identity(SSL_CTX *ctx, const uint8_t *cert, size_t cert_len,
                             const uint8_t *key, size_t key_len) {
    BIO *cbio = BIO_new_mem_buf(cert, (int)cert_len);
    if (!cbio) return -1;
    X509 *leaf = PEM_read_bio_X509(cbio, NULL, NULL, NULL);
    if (!leaf) {
        BIO_free(cbio);
        return -1;
    }
    if (SSL_CTX_use_certificate(ctx, leaf) != 1) {
        X509_free(leaf);
        BIO_free(cbio);
        return -1;
    }
    X509_free(leaf);
    for (;;) {
        X509 *extra = PEM_read_bio_X509(cbio, NULL, NULL, NULL);
        if (!extra) break;
        if (SSL_CTX_add_extra_chain_cert(ctx, extra) != 1) {
            X509_free(extra);
            BIO_free(cbio);
            return -1;
        }
    }
    BIO_free(cbio);

    BIO *kbio = BIO_new_mem_buf(key, (int)key_len);
    if (!kbio) return -1;
    EVP_PKEY *pkey = PEM_read_bio_PrivateKey(kbio, NULL, NULL, NULL);
    BIO_free(kbio);
    if (!pkey) return -1;
    int ok = SSL_CTX_use_PrivateKey(ctx, pkey);
    EVP_PKEY_free(pkey);
    if (ok != 1) return -1;
    if (SSL_CTX_check_private_key(ctx) != 1) return -1;
    return 0;
}

static int load_ca_bundle(SSL_CTX *ctx, const uint8_t *ca, size_t ca_len) {
    if (!ca || ca_len == 0) return 0;
    BIO *bio = BIO_new_mem_buf(ca, (int)ca_len);
    if (!bio) return -1;
    int loaded = 0;
    for (;;) {
        X509 *x = PEM_read_bio_X509(bio, NULL, NULL, NULL);
        if (!x) break;
        X509_STORE *store = SSL_CTX_get_cert_store(ctx);
        if (store) X509_STORE_add_cert(store, x);
        if (SSL_CTX_add_extra_chain_cert(ctx, x) != 1) {
            X509_free(x);
            BIO_free(bio);
            return -1;
        }
        loaded++;
    }
    BIO_free(bio);
    return loaded > 0 ? 0 : -1;
}

static void on_info(const SSL *ssl, int where, int ret) {
    if ((where & SSL_CB_ALERT) == 0) return;
    int desc = ret & 0xff;
    for (int i = 0; i < AAP_TLS_SLOTS; i++) {
        if (slots[i].used && slots[i].ssl == ssl) {
            // Incoming TLS alert records are the peer's verdict; keep them.
            if (slots[i].last_alert == 0) slots[i].last_alert = desc;
            return;
        }
    }
}

static void note_incoming_alerts(AapTls *t, const uint8_t *in, size_t in_len) {
    size_t off = 0;
    while (off + 5 <= in_len) {
        uint8_t typ = in[off];
        size_t rec = ((size_t)in[off + 3] << 8) | (size_t)in[off + 4];
        if (rec > 16384) break;
        if (typ == 0x15 && rec >= 2 && off + 5 + rec <= in_len) {
            t->last_alert = in[off + 6];
        }
        off += 5 + rec;
        if (rec == 0) break;
    }
}

static void sanitize_name(char *s) {
    if (!s) return;
    for (; *s; s++) {
        if (*s == '\n' || *s == '\r') *s = ' ';
    }
}

static void time_str(const ASN1_TIME *t, char *buf, size_t cap) {
    if (!buf || cap == 0) return;
    buf[0] = 0;
    if (!t) return;
    BIO *b = BIO_new(BIO_s_mem());
    if (!b) return;
    if (ASN1_TIME_print(b, t) == 1) {
        int n = BIO_read(b, buf, (int)cap - 1);
        if (n < 0) n = 0;
        buf[n] = 0;
        sanitize_name(buf);
    }
    BIO_free(b);
}

static void days_and_flags(const ASN1_TIME *not_before, const ASN1_TIME *not_after,
                           int *days_remaining, int *expired, int *not_yet) {
    int days = 0, secs = 0;
    *days_remaining = 0;
    *expired = 0;
    *not_yet = 0;
    if (not_after && ASN1_TIME_diff(&days, &secs, NULL, not_after) == 1) {
        if (days < 0 || (days == 0 && secs < 0)) {
            *expired = 1;
            *days_remaining = days < 0 ? days : -1;
        } else {
            *days_remaining = days;
        }
    }
    days = 0;
    secs = 0;
    if (not_before && ASN1_TIME_diff(&days, &secs, NULL, not_before) == 1) {
        if (days > 0 || (days == 0 && secs > 0)) *not_yet = 1;
    }
}

// Inspect PEM identity. Returns bytes written (>=0) or:
// -1 bad certificate PEM, -2 bad private key PEM, -4 bad CA PEM, -5 output overflow.
// Report (newline-separated): subject, issuer, notBefore, notAfter,
// days_remaining, key_match (0/1), expired (0/1), not_yet_valid (0/1).
int aap_cert_inspect(const uint8_t *cert, size_t cert_len,
                     const uint8_t *key, size_t key_len,
                     const uint8_t *ca, size_t ca_len,
                     uint8_t *out, size_t out_cap) {
    ensure_ssl();
    if (!out || out_cap == 0) return -5;
    out[0] = 0;
    if (!cert || cert_len == 0) return -1;
    if (!key || key_len == 0) return -2;

    BIO *cbio = BIO_new_mem_buf(cert, (int)cert_len);
    if (!cbio) return -1;
    X509 *x = PEM_read_bio_X509(cbio, NULL, NULL, NULL);
    BIO_free(cbio);
    if (!x) return -1;

    BIO *kbio = BIO_new_mem_buf(key, (int)key_len);
    if (!kbio) {
        X509_free(x);
        return -2;
    }
    EVP_PKEY *pkey = PEM_read_bio_PrivateKey(kbio, NULL, NULL, NULL);
    BIO_free(kbio);
    if (!pkey) {
        X509_free(x);
        return -2;
    }
    int match = X509_check_private_key(x, pkey) == 1;
    EVP_PKEY_free(pkey);

    if (ca && ca_len > 0) {
        BIO *abio = BIO_new_mem_buf(ca, (int)ca_len);
        if (!abio) {
            X509_free(x);
            return -4;
        }
        X509 *cx = PEM_read_bio_X509(abio, NULL, NULL, NULL);
        BIO_free(abio);
        if (!cx) {
            X509_free(x);
            return -4;
        }
        X509_free(cx);
    }

    char subject[256];
    char issuer[256];
    subject[0] = 0;
    issuer[0] = 0;
    X509_NAME_oneline(X509_get_subject_name(x), subject, sizeof(subject));
    X509_NAME_oneline(X509_get_issuer_name(x), issuer, sizeof(issuer));
    sanitize_name(subject);
    sanitize_name(issuer);

    char nb[64];
    char na[64];
    time_str(X509_get0_notBefore(x), nb, sizeof(nb));
    time_str(X509_get0_notAfter(x), na, sizeof(na));

    int days = 0, expired = 0, not_yet = 0;
    days_and_flags(X509_get0_notBefore(x), X509_get0_notAfter(x), &days, &expired, &not_yet);
    X509_free(x);

    int n = snprintf((char *)out, out_cap, "%s\n%s\n%s\n%s\n%d\n%d\n%d\n%d",
                     subject[0] ? subject : "/",
                     issuer[0] ? issuer : "/",
                     nb[0] ? nb : "-",
                     na[0] ? na : "-",
                     days, match ? 1 : 0, expired, not_yet);
    if (n < 0 || (size_t)n >= out_cap) {
        out[0] = 0;
        return -5;
    }
    return n;
}

static int drain_wbio(AapTls *t, uint8_t *out, size_t out_cap) {
    int pending = BIO_pending(t->wbio);
    if (pending <= 0) return 0;
    if ((size_t)pending > out_cap) return -1;
    int n = BIO_read(t->wbio, out, pending);
    return n < 0 ? -1 : n;
}

int aap_tls_new_ex(int client, const uint8_t *cert, size_t cert_len,
                   const uint8_t *key, size_t key_len,
                   const uint8_t *ca, size_t ca_len) {
    ensure_ssl();
    int id = -1;
    for (int i = 0; i < AAP_TLS_SLOTS; i++) {
        if (!slots[i].used) {
            id = i;
            break;
        }
    }
    if (id < 0) return -1;

    const SSL_METHOD *method = client ? TLS_client_method() : TLS_server_method();
    SSL_CTX *ctx = SSL_CTX_new(method);
    if (!ctx) return -1;
    SSL_CTX_set_min_proto_version(ctx, TLS1_2_VERSION);
    SSL_CTX_set_max_proto_version(ctx, TLS1_2_VERSION);
    SSL_CTX_set_verify(ctx, SSL_VERIFY_NONE, NULL);
    if (load_pem_identity(ctx, cert, cert_len, key, key_len) != 0) {
        SSL_CTX_free(ctx);
        return -1;
    }
    if (load_ca_bundle(ctx, ca, ca_len) != 0) {
        SSL_CTX_free(ctx);
        return -1;
    }

    SSL *ssl = SSL_new(ctx);
    if (!ssl) {
        SSL_CTX_free(ctx);
        return -1;
    }
    BIO *rbio = BIO_new(BIO_s_mem());
    BIO *wbio = BIO_new(BIO_s_mem());
    if (!rbio || !wbio) {
        if (rbio) BIO_free(rbio);
        if (wbio) BIO_free(wbio);
        SSL_free(ssl);
        SSL_CTX_free(ctx);
        return -1;
    }
    SSL_set_bio(ssl, rbio, wbio);
    if (client) SSL_set_connect_state(ssl);
    else SSL_set_accept_state(ssl);

    slots[id].ctx = ctx;
    slots[id].ssl = ssl;
    slots[id].rbio = rbio;
    slots[id].wbio = wbio;
    slots[id].used = 1;
    slots[id].done = 0;
    slots[id].last_alert = 0;
    slots[id].peer_required = 0;
    slots[id].peer_rejected = 0;
    SSL_set_info_callback(ssl, on_info);
    return id;
}

int aap_tls_new(int client, const uint8_t *cert, size_t cert_len,
                const uint8_t *key, size_t key_len) {
    return aap_tls_new_ex(client, cert, cert_len, key, key_len, NULL, 0);
}

// Require a peer certificate that chains to, or is itself, one of the PEM
// certificates in `ca`. Call before the handshake. Returns 0, or -1.
int aap_tls_require_peer(int id, const uint8_t *ca, size_t ca_len) {
    if (id < 0 || id >= AAP_TLS_SLOTS || !slots[id].used || slots[id].done) return -1;
    if (!ca || ca_len == 0) return -1;
    BIO *bio = BIO_new_mem_buf(ca, (int)ca_len);
    if (!bio) return -1;
    X509_STORE *store = X509_STORE_new();
    if (!store) {
        BIO_free(bio);
        return -1;
    }
    int loaded = 0;
    for (;;) {
        X509 *x = PEM_read_bio_X509(bio, NULL, NULL, NULL);
        if (!x) break;
        int ok = X509_STORE_add_cert(store, x);
        X509_free(x);
        if (ok != 1) {
            loaded = 0;
            break;
        }
        loaded++;
    }
    BIO_free(bio);
    ERR_clear_error();
    // PARTIAL_CHAIN lets the caller pin a head unit's own certificate.
    if (loaded == 0 || X509_STORE_set_flags(store, X509_V_FLAG_PARTIAL_CHAIN) != 1 ||
        SSL_set0_verify_cert_store(slots[id].ssl, store) != 1) {
        X509_STORE_free(store);
        return -1;
    }
    SSL_set_verify(slots[id].ssl, SSL_VERIFY_PEER | SSL_VERIFY_FAIL_IF_NO_PEER_CERT, NULL);
    slots[id].peer_required = 1;
    return 0;
}

// 1 when the handshake failed because the peer had no trusted certificate.
int aap_tls_peer_rejected(int id) {
    if (id < 0 || id >= AAP_TLS_SLOTS || !slots[id].used) return 0;
    return slots[id].peer_rejected;
}

int aap_tls_last_alert(int id) {
    if (id < 0 || id >= AAP_TLS_SLOTS || !slots[id].used) return 0;
    return slots[id].last_alert;
}

void aap_tls_free(int id) {
    if (id < 0 || id >= AAP_TLS_SLOTS || !slots[id].used) return;
    SSL_free(slots[id].ssl);
    SSL_CTX_free(slots[id].ctx);
    memset(&slots[id], 0, sizeof(slots[id]));
}

int aap_tls_done(int id) {
    if (id < 0 || id >= AAP_TLS_SLOTS || !slots[id].used) return 0;
    return slots[id].done;
}

int aap_tls_handshake(int id, const uint8_t *in, size_t in_len,
                      uint8_t *out, size_t out_cap) {
    if (id < 0 || id >= AAP_TLS_SLOTS || !slots[id].used) return -1;
    AapTls *t = &slots[id];
    if (in_len > 0) {
        note_incoming_alerts(t, in, in_len);
        if (BIO_write(t->rbio, in, (int)in_len) <= 0) return -1;
    }
    if (!t->done) {
        ERR_clear_error();
        int r = SSL_do_handshake(t->ssl);
        if (r == 1) {
            t->done = 1;
        } else {
            int err = SSL_get_error(t->ssl, r);
            if (err != SSL_ERROR_WANT_READ && err != SSL_ERROR_WANT_WRITE) {
                int why = ERR_GET_REASON(ERR_peek_last_error());
                if (t->peer_required && (why == SSL_R_CERTIFICATE_VERIFY_FAILED ||
                                         why == SSL_R_PEER_DID_NOT_RETURN_A_CERTIFICATE)) {
                    t->peer_rejected = 1;
                }
                ERR_clear_error();
                return -1;
            }
        }
    }
    return drain_wbio(t, out, out_cap);
}

int aap_tls_encrypt(int id, const uint8_t *in, size_t in_len,
                    uint8_t *out, size_t out_cap) {
    if (id < 0 || id >= AAP_TLS_SLOTS || !slots[id].used || !slots[id].done) return -1;
    AapTls *t = &slots[id];
    size_t off = 0;
    while (off < in_len) {
        int n = SSL_write(t->ssl, in + off, (int)(in_len - off));
        if (n <= 0) return -1;
        off += (size_t)n;
    }
    return drain_wbio(t, out, out_cap);
}

int aap_tls_decrypt(int id, const uint8_t *in, size_t in_len,
                    uint8_t *out, size_t out_cap) {
    if (id < 0 || id >= AAP_TLS_SLOTS || !slots[id].used || !slots[id].done) return -1;
    AapTls *t = &slots[id];
    if (in_len > 0) {
        if (BIO_write(t->rbio, in, (int)in_len) <= 0) return -1;
    }
    size_t got = 0;
    for (;;) {
        if (got >= out_cap) break;
        int n = SSL_read(t->ssl, out + got, (int)(out_cap - got));
        if (n > 0) {
            got += (size_t)n;
            continue;
        }
        int err = SSL_get_error(t->ssl, n);
        if (err == SSL_ERROR_WANT_READ || err == SSL_ERROR_WANT_WRITE) break;
        if (n == 0) break;
        return -1;
    }
    // Drain any handshake/alert bytes OpenSSL queued while reading.
    uint8_t discard[256];
    while (BIO_pending(t->wbio) > 0) {
        if (BIO_read(t->wbio, discard, (int)sizeof(discard)) <= 0) break;
    }
    return (int)got;
}
