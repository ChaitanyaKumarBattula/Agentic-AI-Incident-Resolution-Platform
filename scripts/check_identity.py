from src.security import configured_users
if __name__=='__main__':
    try:
        users=configured_users()
        if not {'HR01','HR02'}<=set(u['role'] for u in users):raise ValueError('both roles required')
    except (ValueError,TypeError,KeyError):
        print('FAIL - Configure distinct identities and tokens of at least 20 characters.');raise SystemExit(1)
    print('Identity configuration valid (tokens not displayed).')
