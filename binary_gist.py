#!/usr/bin/env python3

import sys
import os
import subprocess
import shutil
import tempfile
import json

def get_git_config(key):
    try:
        result = subprocess.run(['git', 'config', '--global', key], capture_output=True, text=True)
        if result.returncode != 0:
            return None
        val = result.stdout.strip()
        return val if val else None
    except Exception:
        return None

def set_git_config(key, value):
    subprocess.run(['git', 'config', '--global', key, value], check=True)

def ensure_git_config():
    # Email
    email = get_git_config('user.email')
    if not email:
        print("Email unset. Fetching from GitHub...")
        fetched_email = None
        
        # Strategy 1: gh api user/emails
        try:
            proc = subprocess.run(['gh', 'api', 'user/emails', '--jq', '.[0].email'], capture_output=True, text=True, check=True)
            fetched_email = proc.stdout.strip()
        except subprocess.CalledProcessError as e:
            print(f"Debug: 'gh api user/emails' failed: {e.stderr.strip() if e.stderr else 'No stderr'}")

        # Strategy 2: gh api user --jq .email (Public email)
        if not fetched_email:
             print("Falling back to public profile email...")
             try:
                proc = subprocess.run(['gh', 'api', 'user', '--jq', '.email'], capture_output=True, text=True, check=True)
                fetched_email = proc.stdout.strip()
                if fetched_email == "null": fetched_email = None
             except subprocess.CalledProcessError as e:
                print(f"Debug: 'gh api user' (email) failed: {e.stderr.strip() if e.stderr else 'No stderr'}")
        
        # Strategy 3: Construct noreply email
        if not fetched_email:
            print("Falling back to noreply email...")
            try:
                proc = subprocess.run(['gh', 'api', 'user', '--jq', '{id: .id, login: .login}'], capture_output=True, text=True, check=True)
                user_info = json.loads(proc.stdout)
                if user_info.get('id') and user_info.get('login'):
                    fetched_email = f"{user_info['id']}+{user_info['login']}@users.noreply.github.com"
            except subprocess.CalledProcessError as e:
                 print(f"Debug: 'gh api user' (id/login) failed: {e.stderr.strip() if e.stderr else 'No stderr'}")
            except json.JSONDecodeError:
                 print("Debug: Failed to parse user info JSON.")

        if fetched_email:
            set_git_config('user.email', fetched_email)
            print(f"Global email set to: {fetched_email}")
        else:
            print("Warning: Could not fetch or determine email from GitHub. Git commits might fail.")

    else:
        print(f"Email already set to: {email}")

    # Name
    name = get_git_config('user.name')
    if not name:
        print("Name unset. Fetching from GitHub...")
        try:
            # gh api user --jq '.name'
            proc = subprocess.run(['gh', 'api', 'user', '--jq', '.name'], capture_output=True, text=True, check=True)
            fetched_name = proc.stdout.strip()
            if fetched_name:
                set_git_config('user.name', fetched_name)
                print(f"Global name set to: {fetched_name}")
            else:
                print("Warning: Could not fetch name from GitHub.")
        except subprocess.CalledProcessError as e:
             print(f"Warning: Failed to fetch name from GitHub via gh cli: {e.stderr.strip() if e.stderr else 'No stderr'}")
    else:
         print(f"Name already set to: {name}")

def main():
    if len(sys.argv) < 2:
        print("Usage: binary-gist <file_path>")
        sys.exit(1)

    file_path = os.path.abspath(sys.argv[1])
    if not os.path.exists(file_path):
        print(f"Error: File '{file_path}' does not exist.")
        sys.exit(1)

    try:
        ensure_git_config()
    except Exception as e:
        print(f"Warning: Failed to check/set git config: {e}")

    # url = !echo "foo" | gh gist create
    try:
        # Create a gist with content "foo"
        process = subprocess.Popen(['gh', 'gist', 'create'], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        stdout, stderr = process.communicate(input="foo")
        
        if process.returncode != 0:
            print(f"Error creating gist: {stderr}")
            sys.exit(1)
            
        url_output = stdout.strip().splitlines()
        # url = [x for x in url if "gist.github.com" in x][0]
        url = next((x for x in url_output if "gist.github.com" in x), None)
        
        if not url:
            print(f"Error: Could not find gist URL in output: {stdout}")
            sys.exit(1)
            
    except FileNotFoundError:
        print("Error: 'gh' command not found. Please install GitHub CLI.")
        sys.exit(1)

    gist_hash = url.split("/")[-1]
    
    with tempfile.TemporaryDirectory() as temp_dir:
        # git clone
        clone_url = f"https://gist.github.com/{gist_hash}.git"
        
        try:
            subprocess.run(['git', 'clone', clone_url, temp_dir], check=True, capture_output=True)
            
            # cp "$file_path" .
            dest_path = os.path.join(temp_dir, os.path.basename(file_path))
            shutil.copy2(file_path, dest_path)
            
            # git add .
            subprocess.run(['git', 'add', '.'], cwd=temp_dir, check=True, capture_output=True)
            
            # git rm gistfile0.txt
            gistfile = os.path.join(temp_dir, 'gistfile0.txt')
            if os.path.exists(gistfile):
                 subprocess.run(['git', 'rm', 'gistfile0.txt'], cwd=temp_dir, check=True, capture_output=True)

            # git commit
            subprocess.run(['git', 'commit', '-m', f"Add {os.path.basename(file_path)}"], cwd=temp_dir, check=True, capture_output=True)
            
            # git push
            subprocess.run(['git', 'push'], cwd=temp_dir, check=True, capture_output=True)
            
            print(f"Uploaded {file_path} to {url}")
            
        except subprocess.CalledProcessError as e:
            print("Failed to upload file.")
            if e.stdout:
                print(e.stdout.decode())
            if e.stderr:
                print(e.stderr.decode())
            sys.exit(1)

if __name__ == "__main__":
    main()
