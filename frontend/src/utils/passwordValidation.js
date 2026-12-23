export function passwordBytes(password) {
    return new TextEncoder().encode(password).length;
}
export function validateNewPassword(password) {
    if (passwordBytes(password) > 72) return 'Password must not exceed 72 UTF-8 bytes.';
    if ([...password].length < 8) return 'Password must contain at least 8 characters.';
    return '';
}
