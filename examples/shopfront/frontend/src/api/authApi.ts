import { client } from './client'

export async function login(email: string, password: string) {
  const res = await client.post('/auth/login', { email, password })
  localStorage.setItem('token', res.data.access_token)
}
