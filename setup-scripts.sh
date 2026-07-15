#!/bin/bash
# GhostForge AI - Setup Scripts as Executable
# This script makes all automation scripts executable on Unix/Linux/Mac

# Colors
GREEN='\033[0;32m'
BLUE='\033[0;34m'
NC='\033[0m'

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SCRIPTS_DIR="$PROJECT_DIR/scripts"

echo -e "${BLUE}Setting up GhostForge AI automation scripts...${NC}"
echo ""

# Make all shell scripts executable
if [ -d "$SCRIPTS_DIR" ]; then
    echo -e "${BLUE}Making scripts executable:${NC}"
    
    chmod +x "$SCRIPTS_DIR/setup.sh"
    echo -e "${GREEN}✓${NC} setup.sh"
    
    chmod +x "$SCRIPTS_DIR/start.sh"
    echo -e "${GREEN}✓${NC} start.sh"
    
    chmod +x "$SCRIPTS_DIR/stop.sh"
    echo -e "${GREEN}✓${NC} stop.sh"
    
    chmod +x "$SCRIPTS_DIR/health-check.sh"
    echo -e "${GREEN}✓${NC} health-check.sh"
    
    chmod +x "$SCRIPTS_DIR/reset.sh"
    echo -e "${GREEN}✓${NC} reset.sh"
    
    chmod +x "$SCRIPTS_DIR/verify-env.sh"
    echo -e "${GREEN}✓${NC} verify-env.sh"
    
    chmod +x "$SCRIPTS_DIR/test-all.sh"
    echo -e "${GREEN}✓${NC} test-all.sh"
    
    chmod +x "$SCRIPTS_DIR/backup-all.sh"
    echo -e "${GREEN}✓${NC} backup-all.sh"
    
    chmod +x "$SCRIPTS_DIR/migrate.sh"
    echo -e "${GREEN}✓${NC} migrate.sh"
    
    echo ""
    echo -e "${GREEN}✓ All scripts are now executable!${NC}"
    echo ""
else
    echo "Scripts directory not found at $SCRIPTS_DIR"
    exit 1
fi

# Verify Makefile
if [ -f "$PROJECT_DIR/Makefile" ]; then
    echo -e "${GREEN}✓${NC} Makefile is present"
else
    echo "Makefile not found!"
    exit 1
fi

echo ""
echo -e "${BLUE}Setup complete!${NC}"
echo ""
echo -e "You can now use:"
echo -e "  ${GREEN}make help${NC}    - Show all available commands"
echo -e "  ${GREEN}make setup${NC}   - Initialize the project"
echo -e "  ${GREEN}make up${NC}      - Start all services"
echo ""
