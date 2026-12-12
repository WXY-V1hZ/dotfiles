```shell
sudo dnf install git ansible-core
git clone https://github.com/WXY-V1hZ/dotfiles.git ~/dotfiles
cd ~/dotfiles
ansible-galaxy collection install -r requirements.yml
ansible-playbook -i "localhost," -c local -K ansible.yml
```


